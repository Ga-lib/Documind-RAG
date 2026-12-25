"""FastAPI application entrypoint."""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse

from app.api.routes import ask, auth, documents, health, upload
from app.config.settings import settings
from app.database import DatabaseUnavailable
from app.utils.logger import get_logger

logger = get_logger(__name__)
STATIC_DIR = Path(__file__).parent / "static"


@asynccontextmanager
async def lifespan(_: FastAPI):
    logger.info("%s v%s starting", settings.app_name, settings.app_version)
    yield
    logger.info("%s shutting down", settings.app_name)


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="A retrieval-augmented document question-answering system.",
    lifespan=lifespan,
)


@app.exception_handler(DatabaseUnavailable)
def database_unavailable(_: Request, exc: DatabaseUnavailable):
    logger.error("Database unavailable: %s", exc)
    return JSONResponse({"detail": "The database is not available right now. Please try again."}, 503)


@app.middleware("http")
async def always_check_for_new_page_files(request: Request, call_next):
    """Browsers may keep the page and its script, but must ask if they changed."""
    response = await call_next(request)
    if request.url.path == "/" or request.url.path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-cache"
    return response


app.include_router(health.router)
app.include_router(auth.router)
app.include_router(documents.router)
app.include_router(upload.router)
app.include_router(ask.router)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/", include_in_schema=False)
def serve_frontend():
    return FileResponse(STATIC_DIR / "index.html")
