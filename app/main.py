import logging
import mimetypes
import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.routers import (admin_donor_request_management, admin_ops_router, admin_user_management, ai_router,
                         auth_router, dashboard, donors_router, facilities_router, notifications_router,
                         requests_router)
from app.services.audit import AuditMiddleware

# Windows registry can map .js to text/plain, which browsers refuse for ES modules.
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/css", ".css")

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("app")


app = FastAPI(
    title="LifeLink - Blood Donation Management System API",
    description="Donor & blood bank management, geo-location alerts, AI matching/screening and admin analytics.",
    version="2.0.0",
)

app.add_middleware(AuditMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:3000,http://localhost:5173").split(",") if o.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

for r in (auth_router, donors_router, requests_router, facilities_router, notifications_router, ai_router,
          admin_user_management, admin_donor_request_management, admin_ops_router, dashboard):
    app.include_router(r.router)

if FRONTEND_DIR.is_dir():
    app.mount("/app", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")


@app.get("/", include_in_schema=False)
def root():
    return RedirectResponse(url="/app/")


@app.get("/api")
def api_info():
    return {"message": "LifeLink Blood Donation Management System API", "version": app.version, "docs": "/docs", "app": "/app/"}


@app.get("/health")
def health_check():
    return {"status": "healthy"}
