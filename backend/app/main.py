import logging
import os
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.routes import auth, businesses, okved
from app.services.okved_import import import_okved_catalog
from app.core.config import settings

app = FastAPI(title="BMS API", version="0.1.0", description="Business Monitoring System API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "X-CSRF-Token"],
)
app.include_router(auth.router, prefix="/api/v1")
app.include_router(businesses.router, prefix="/api/v1")
app.include_router(okved.router, prefix="/api/v1")

@app.on_event("startup")
def import_official_okved_catalog_when_requested():
    if os.getenv("BMS_IMPORT_OKVED_ON_STARTUP", "").lower() == "true":
        try:
            import_okved_catalog()
        except Exception:
            logging.getLogger(__name__).exception("ОКВЭД sync failed; API startup continues")


@app.get("/health", tags=["system"])
def health():
    return {"status": "ok", "service": "bms-api"}


# In the Render single-origin deployment, FastAPI serves the built Vue app as well.
# Local Docker Compose keeps the frontend in its own container, so this is optional.
frontend_dist = Path(__file__).resolve().parents[1] / "frontend_dist"
if frontend_dist.is_dir():
    assets_dir = frontend_dist / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_frontend(full_path: str):
        if full_path == "api" or full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not found")

        root = frontend_dist.resolve()
        requested = (root / full_path).resolve()
        if root not in requested.parents and requested != root:
            raise HTTPException(status_code=404, detail="Not found")
        if requested.is_file():
            return FileResponse(requested)
        return FileResponse(root / "index.html")
