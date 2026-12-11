# -*- coding: utf-8 -*-
"""Point d'entrée applicatif ISSINDUST-SPI v10.2.0 HABILITATION."""
from __future__ import annotations

import os
import threading
import webbrowser

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .api import router as api_router
from .config import Config
from .db import DB

app = FastAPI(title="ISSINDUST-SPI", version=Config.VERSION)
app.state.db = DB()
app.include_router(api_router)

STATIC_DIR = os.path.join(os.path.dirname(__file__), "static")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

# --- En-têtes de sécurité (durcissement v8 ; cf. SECURITY.md) ---
# CSP : script-src 'self' (aucun JS externe, compatible hors-ligne),
# style-src 'unsafe-inline' requis par les styles dynamiques de la SPA.
CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
       "img-src 'self' data:; font-src 'self'; connect-src 'self'; "
       "frame-ancestors 'none'; base-uri 'self'; form-action 'self'")


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["Content-Security-Policy"] = CSP
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    if request.url.path.startswith("/api"):
        response.headers["Cache-Control"] = "no-store"
    # v9.5.0 : les pages et actifs statiques doivent toujours être revalidés —
    # sans cela le navigateur garde l'ancien app.js (ex. libellés de modules obsolètes)
    # après une mise à jour du logiciel.
    if request.url.path == "/" or request.url.path.startswith("/static"):
        response.headers["Cache-Control"] = "no-cache"
    return response


@app.get("/")
def index():
    return FileResponse(os.path.join(STATIC_DIR, "index.html"))


@app.get("/health")
def health():
    return {"status": "ok", "version": Config.VERSION, "codename": Config.CODENAME}


def run() -> int:
    import uvicorn
    url = f"http://{Config.HOST}:{Config.PORT}"
    print(f"ISSINDUST-SPI v{Config.VERSION} '{Config.CODENAME}' → {url}")
    print("Connexion : admin / admin (à changer immédiatement — le logiciel l'exige).")
    threading.Timer(1.2, lambda: webbrowser.open(url)).start()
    uvicorn.run(app, host=Config.HOST, port=Config.PORT, log_level="warning")
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
