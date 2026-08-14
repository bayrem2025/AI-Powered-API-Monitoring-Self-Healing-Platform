"""
Internal Management Application entry point.
Mounts REST APIs, Strawberry GraphQL router, and Web UI.
"""

from pathlib import Path
from fastapi import FastAPI
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from internal_app.config import APP_TITLE, APP_DESCRIPTION, APP_VERSION
from internal_app.db import init_internal_db
from internal_app.rest.system_router import router as system_router
from internal_app.rest.incidents_router import router as incidents_router
from internal_app.rest.settings_router import router as settings_router
from internal_app.graphql.router import graphql_router

internal_app = FastAPI(
    title=APP_TITLE,
    description=APP_DESCRIPTION,
    version=APP_VERSION,
    docs_url="/docs",
    openapi_url="/openapi.json",
)

# Initialize Database
init_internal_db()

# Mount REST Routers under /api/v1
internal_app.include_router(system_router, prefix="/api/v1")
internal_app.include_router(incidents_router, prefix="/api/v1")
internal_app.include_router(settings_router, prefix="/api/v1")

# Mount GraphQL Router under /graphql
internal_app.include_router(graphql_router, prefix="/graphql")

# Mount UI static files
UI_DIR = Path(__file__).resolve().parent / "ui"
internal_app.mount("/ui", StaticFiles(directory=UI_DIR, html=True), name="ui")


@internal_app.get("/")
async def root_redirect():
    """Redirects to the internal web dashboard interface."""
    return RedirectResponse(url="/internal/ui/")
