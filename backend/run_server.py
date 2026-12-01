"""Windows-safe FastAPI/Uvicorn launcher using SelectorEventLoop for Psycopg 3 async."""

import asyncio
import sys

import uvicorn


async def main() -> None:
    config = uvicorn.Config("app.main:app", host="127.0.0.1", port=8001, loop="none")
    server = uvicorn.Server(config)
    await server.serve()


if __name__ == "__main__":
    if sys.platform == "win32":
        asyncio.run(main(), loop_factory=asyncio.SelectorEventLoop)
    else:
        asyncio.run(main())
