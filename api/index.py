"""Vercel serverless entrypoint for the AutoInsure AI FastAPI application."""

from pathlib import Path
import sys
from typing import Any
from urllib.parse import parse_qsl, urlencode

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.main import app  # noqa: E402


class _VercelRewritePathMiddleware:
    """Restore original /api/* path when Vercel rewrites requests to /api/index.py."""

    def __init__(self, asgi_app: Any) -> None:
        self._app = asgi_app

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope.get("type") in ("http", "websocket") and scope.get("path") in ("/api/index.py", "/index.py"):
            raw_qs = scope.get("query_string", b"")
            if raw_qs:
                params = parse_qsl(raw_qs.decode("latin-1"), keep_blank_values=True)
                restored_path: str | None = None
                remaining: list[tuple[str, str]] = []
                for k, v in params:
                    if k == "__vercel_path" and restored_path is None:
                        restored_path = v
                    else:
                        remaining.append((k, v))
                if restored_path and restored_path.startswith("/"):
                    scope["path"] = restored_path
                    scope["raw_path"] = restored_path.encode("utf-8")
                    scope["query_string"] = urlencode(remaining).encode("latin-1")
        await self._app(scope, receive, send)


app.add_middleware(_VercelRewritePathMiddleware)
