# -*- coding: utf-8 -*-
"""Point d'entrée applicatif ISSINDUST-SPI v7 NEXUS."""
from __future__ import annotations

import threading
import time
import webbrowser

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .api import router as api_router
from .config import Config
from .db import DB

app = FastAPI(title="ISSINDUST-SPI", version=Config.VERSION)
app.state.db = DB()
app.include_router(api_router)

STATIC_DIR = os_dir = __import__("os").path.join(__import__("os").path.dirname(__file__), "static")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/")
def index():
    return FileResponse(__import__("os").path.join(STATIC_DIR, "index.html"))


@app.get("/health")
def health():
    return {"status": "ok", "version": Config.VERSION, "codename": Config.CODENAME}


def run() -> int:
    import uvicorn
    url = f"http://{Config.HOST}:{Config.PORT}"
    print(f"ISSINDUST-SPI v{Config.VERSION} '{Config.CODENAME}' → {url}")
    print("Connexion : admin / admin (à changer immédiatement).")
    threading.Timer(1.2, lambda: webbrowser.open(url)).start()
    uvicorn.run(app, host=Config.HOST, port=Config.PORT, log_level="warning")
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
