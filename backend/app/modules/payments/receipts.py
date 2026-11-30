"""Verified Payment Receipt PDF generation & private storage persistence."""

from datetime import datetime
from uuid import UUID

from app.modules.payments.state_machine import paise_to_inr_str


def _pdf_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def build_payment_receipt_pdf(
    *,
    merchant_name: str,
    receipt_number: str,
    payment_id: UUID,
    gateway_payment_id: str,
    customer_id: UUID,
    policy_reference: str,
    purpose: str,
    amount_paise: int,
    currency: str,
    payment_status: str,
    captured_at: datetime,
) -> bytes:
    """Generate a valid single-page PDF payment receipt (never fabricates GST/tax invoices)."""
    lines = [
        f"{merchant_name} - PAYMENT RECEIPT",
        "Document Type: Payment Receipt (Not an Insurer Tax Invoice)",
        f"Receipt Number: {receipt_number}",
        f"Transaction ID: {payment_id}",
        f"Gateway Payment Ref: {gateway_payment_id}",
        f"Customer Ref: {str(customer_id)[:8]}****",
        f"Policy Reference: {policy_reference}",
        f"Purpose: {purpose}",
        f"Amount Paid: {currency} {paise_to_inr_str(amount_paise)}",
        f"Payment Status: {payment_status}",
        f"Captured At (UTC): {captured_at.isoformat()}",
        "Note: Insurer policy issuance & tax invoices are issued separately by the insurer.",
    ]
    stream_ops = ["BT", "/F1 11 Tf", "50 760 Td", "18 TL"]
    for idx, line in enumerate(lines):
        if idx == 0:
            stream_ops.append(f"({_pdf_escape(line)}) Tj")
        else:
            stream_ops.append(f"T* ({_pdf_escape(line)}) Tj")
    stream_ops.append("ET")
    stream_data = "\n".join(stream_ops).encode("latin-1", errors="replace")

    objects: list[bytes] = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        (
            b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
            b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >> endobj\n"
        ),
        b"4 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n",
        (
            f"5 0 obj << /Length {len(stream_data)} >>\nstream\n".encode("ascii")
            + stream_data
            + b"\nendstream endobj\n"
        ),
    ]

    pdf = bytearray(b"%PDF-1.4\n")
    offsets: list[int] = [0]
    for obj in objects:
        offsets.append(len(pdf))
        pdf.extend(obj)
    xref_pos = len(pdf)
    pdf.extend(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode("ascii"))
    for off in offsets[1:]:
        pdf.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    pdf.extend(
        f"trailer << /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode(
            "ascii"
        )
    )
    return bytes(pdf)
