"""Dedicated PaddleOCR & PDF-to-Image Document OCR Provider Abstraction (Stage E)."""

import io
import time
from dataclasses import dataclass, field
from typing import Any, Protocol

from PIL import Image, UnidentifiedImageError

from app.core.config import Settings
from app.core.logging import get_logger
from app.modules.documents.registry import redact_sensitive_ocr_text

logger = get_logger(__name__)


@dataclass(frozen=True)
class OCRLine:
    page_number: int
    text: str
    confidence: float
    bbox: list[list[float]] = field(default_factory=list)


@dataclass(frozen=True)
class OCRPageResult:
    page_number: int
    lines: list[OCRLine]
    mean_confidence: float
    is_blank: bool
    is_low_resolution: bool
    width: int
    height: int


@dataclass(frozen=True)
class OCROutput:
    provider: str
    model_version: str
    language: str
    success: bool
    pages: list[OCRPageResult]
    page_count: int
    mean_confidence: float
    full_text_redacted: str
    processing_duration_ms: int
    failure_category: str | None = None
    safe_error_message: str | None = None


class DocumentOCRProvider(Protocol):
    def process_document(
        self,
        *,
        raw_bytes: bytes,
        mime_type: str,
        language: str = "en",
        max_pdf_pages: int = 30,
    ) -> OCROutput: ...


class UnavailableOCRProvider:
    def process_document(
        self,
        *,
        raw_bytes: bytes,
        mime_type: str,
        language: str = "en",
        max_pdf_pages: int = 30,
    ) -> OCROutput:
        return OCROutput(
            provider="unavailable",
            model_version="none",
            language=language,
            success=False,
            pages=[],
            page_count=0,
            mean_confidence=0.0,
            full_text_redacted="",
            processing_duration_ms=0,
            failure_category="ocr_provider_unavailable",
            safe_error_message="OCR processing service is currently unavailable.",
        )


def render_document_pages(
    *,
    raw_bytes: bytes,
    mime_type: str,
    max_pdf_pages: int = 30,
) -> list[Image.Image]:
    """Safely render PDF pages (via pypdfium2) or load raster image into RGB PIL Images."""
    if mime_type == "application/pdf":
        try:
            import pypdfium2 as pdfium
        except ImportError as exc:
            raise RuntimeError("PDF rendering library pypdfium2 is not installed.") from exc

        pdf = pdfium.PdfDocument(raw_bytes)
        try:
            n_pages = len(pdf)
            if n_pages == 0:
                raise ValueError("PDF document contains 0 pages.")
            if n_pages > max_pdf_pages:
                raise ValueError(f"PDF page count ({n_pages}) exceeds maximum limit of {max_pdf_pages} pages.")
            images: list[Image.Image] = []
            for idx in range(n_pages):
                page = pdf[idx]
                bitmap = page.render(scale=2.0)
                pil_img = bitmap.to_pil().convert("RGB")
                images.append(pil_img)
            return images
        finally:
            pdf.close()

    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            return [img.convert("RGB")]
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise ValueError("Image document is corrupt or unreadable.") from exc


def _parse_paddle_result(raw_result: Any, page_number: int) -> list[OCRLine]:
    """Parse both PaddleOCR 2.x nested lists and 3.x dict/OCRResult outputs."""
    lines: list[OCRLine] = []
    if not raw_result:
        return lines

    # PaddleOCR 3.x predict() returns list of result dicts/objects with rec_texts, rec_scores, dt_polys
    first = raw_result[0] if isinstance(raw_result, list) and raw_result else raw_result
    if isinstance(first, dict) or (hasattr(first, "get") and "rec_texts" in first):
        texts = first.get("rec_texts") or []
        scores = first.get("rec_scores") or []
        polys = first.get("dt_polys") or first.get("rec_polys") or []
        for i, txt in enumerate(texts):
            if not str(txt).strip():
                continue
            conf = float(scores[i]) if i < len(scores) else 0.0
            poly = polys[i] if i < len(polys) else []
            bbox = [[float(pt[0]), float(pt[1])] for pt in poly] if poly is not None and len(poly) > 0 else []
            lines.append(OCRLine(page_number=page_number, text=str(txt).strip(), confidence=round(conf, 4), bbox=bbox))
        return lines

    # PaddleOCR 2.x ocr() returns [ [ [bbox, (text, conf)], ... ] ]
    page_items = first if isinstance(first, list) else []
    for item in page_items:
        if not isinstance(item, (list, tuple)) or len(item) < 2:
            continue
        bbox_raw, text_conf = item[0], item[1]
        if isinstance(text_conf, (list, tuple)) and len(text_conf) >= 2:
            txt = str(text_conf[0]).strip()
            conf = float(text_conf[1])
            bbox = [[float(pt[0]), float(pt[1])] for pt in bbox_raw] if isinstance(bbox_raw, list) else []
            if txt:
                lines.append(OCRLine(page_number=page_number, text=txt, confidence=round(conf, 4), bbox=bbox))
    return lines


class PaddleOCRProvider:
    """Isolated PaddleOCR engine wrapper with lazy initialization and structured output."""

    _instances: dict[tuple[str, bool], Any] = {}

    def __init__(self, settings: Settings) -> None:
        self.use_gpu = settings.ocr_use_gpu
        self.max_pdf_pages = settings.ocr_max_pdf_pages

    def _get_engine(self, language: str) -> Any:
        if language not in ("en", "ta"):
            raise ValueError(f"Unsupported OCR language '{language}'. Supported: en (verified), ta (experimental).")
        # Map 'en' -> 'en'; Tamil requires separate model evaluation, map 'ta' -> 'ta' if supported
        key = (language, self.use_gpu)
        if key not in self._instances:
            from paddleocr import PaddleOCR

            # PaddleOCR 3.x uses device="cpu"/"gpu"; 2.x uses use_gpu=bool
            try:
                engine = PaddleOCR(lang=language, device="gpu" if self.use_gpu else "cpu")
            except TypeError:
                engine = PaddleOCR(lang=language, use_gpu=self.use_gpu, show_log=False)
            self._instances[key] = engine
        return self._instances[key]

    def process_document(
        self,
        *,
        raw_bytes: bytes,
        mime_type: str,
        language: str = "en",
        max_pdf_pages: int = 30,
    ) -> OCROutput:
        t0 = time.monotonic()
        effective_max_pages = min(max_pdf_pages, self.max_pdf_pages)
        try:
            images = render_document_pages(
                raw_bytes=raw_bytes,
                mime_type=mime_type,
                max_pdf_pages=effective_max_pages,
            )
        except ValueError as exc:
            return OCROutput(
                provider="paddleocr",
                model_version="paddleocr-unknown",
                language=language,
                success=False,
                pages=[],
                page_count=0,
                mean_confidence=0.0,
                full_text_redacted="",
                processing_duration_ms=int((time.monotonic() - t0) * 1000),
                failure_category="document_render_failed",
                safe_error_message=str(exc),
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning("ocr_render_error", err=type(exc).__name__)
            return OCROutput(
                provider="paddleocr",
                model_version="paddleocr-unknown",
                language=language,
                success=False,
                pages=[],
                page_count=0,
                mean_confidence=0.0,
                full_text_redacted="",
                processing_duration_ms=int((time.monotonic() - t0) * 1000),
                failure_category="document_render_error",
                safe_error_message="Failed to render document pages for OCR.",
            )

        try:
            engine = self._get_engine(language)
            import paddleocr as _poc

            model_ver = f"paddleocr-{getattr(_poc, '__version__', '3.x')}"
        except Exception as exc:  # noqa: BLE001
            logger.warning("paddleocr_init_failed", err=type(exc).__name__)
            return OCROutput(
                provider="paddleocr",
                model_version="paddleocr-unavailable",
                language=language,
                success=False,
                pages=[],
                page_count=len(images),
                mean_confidence=0.0,
                full_text_redacted="",
                processing_duration_ms=int((time.monotonic() - t0) * 1000),
                failure_category="ocr_initialization_failed",
                safe_error_message="PaddleOCR engine could not be initialized.",
            )

        try:
            import numpy as np
        except ImportError:
            logger.warning("paddleocr_numpy_missing")
            return OCROutput(
                provider="paddleocr",
                model_version="paddleocr-unavailable",
                language=language,
                success=False,
                pages=[],
                page_count=len(images),
                mean_confidence=0.0,
                full_text_redacted="",
                processing_duration_ms=int((time.monotonic() - t0) * 1000),
                failure_category="ocr_initialization_failed",
                safe_error_message="PaddleOCR runtime dependencies are not installed.",
            )

        page_results: list[OCRPageResult] = []
        all_confs: list[float] = []
        text_chunks: list[str] = []

        for idx, pil_img in enumerate(images, start=1):
            w, h = pil_img.size
            is_low_res = w < 300 or h < 300
            img_arr = np.array(pil_img)
            try:
                if hasattr(engine, "predict"):
                    raw_res = list(engine.predict(img_arr))
                else:
                    raw_res = engine.ocr(img_arr, cls=True)
                lines = _parse_paddle_result(raw_res, page_number=idx)
            except Exception as exc:  # noqa: BLE001
                logger.warning("paddleocr_page_failed", page=idx, err=type(exc).__name__)
                lines = []

            page_confs = [ln.confidence for ln in lines]
            page_mean = round(sum(page_confs) / len(page_confs), 4) if page_confs else 0.0
            all_confs.extend(page_confs)
            if lines:
                text_chunks.append("\n".join(ln.text for ln in lines))

            page_results.append(
                OCRPageResult(
                    page_number=idx,
                    lines=lines,
                    mean_confidence=page_mean,
                    is_blank=(len(lines) == 0),
                    is_low_resolution=is_low_res,
                    width=w,
                    height=h,
                )
            )

        overall_conf = round(sum(all_confs) / len(all_confs), 4) if all_confs else 0.0
        redacted_text = redact_sensitive_ocr_text("\n\n".join(text_chunks))
        duration_ms = int((time.monotonic() - t0) * 1000)

        return OCROutput(
            provider="paddleocr",
            model_version=model_ver,
            language=language,
            success=True,
            pages=page_results,
            page_count=len(images),
            mean_confidence=overall_conf,
            full_text_redacted=redacted_text,
            processing_duration_ms=duration_ms,
        )


def get_ocr_provider(settings: Settings) -> DocumentOCRProvider:
    if settings.ocr_provider_mode == "unavailable":
        return UnavailableOCRProvider()
    return PaddleOCRProvider(settings)
