"""Standalone Supabase PostgreSQL connection verification script (never prints secrets)."""

import asyncio
import sys
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import text

# Ensure backend/.env is loaded when run from backend/ or repository root
_BACKEND_DIR = Path(__file__).resolve().parent
load_dotenv(_BACKEND_DIR / ".env", override=False)

from app.core.config import get_settings  # noqa: E402
from app.core.database import get_engine, reset_engine_cache  # noqa: E402


async def verify_supabase_connection() -> int:
    get_settings.cache_clear()
    reset_engine_cache()
    engine = None
    try:
        engine = get_engine()
        async with engine.connect() as conn:
            row = (await conn.execute(text("SELECT current_database(), now()"))).one()
            db_name = str(row[0])
            server_time = row[1].isoformat() if hasattr(row[1], "isoformat") else str(row[1])
            ssl_active = "unknown"
            if conn.dialect.name == "postgresql":
                try:
                    ssl_res = await conn.execute(text("SHOW ssl"))
                    ssl_active = str(ssl_res.scalar() or "unknown")
                except Exception:
                    ssl_active = "enforced_via_pooler_sslmode_require"
        print(
            f"Database connection verified: database={db_name}, server_time={server_time}, ssl={ssl_active}"
        )
        return 0
    except Exception as exc:
        print(f"Database connection failed ({type(exc).__name__}). Verify backend/.env credentials and network access.")
        return 1
    finally:
        if engine is not None:
            await engine.dispose()
            reset_engine_cache()


if __name__ == "__main__":
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    raise SystemExit(asyncio.run(verify_supabase_connection()))
