import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import settings
from app.routers import admin, billing, orchestrator, video
from app.services.cleanup import cleanup_old_files, get_storage_stats

logger = logging.getLogger(__name__)


async def _cleanup_loop():
    """Run cleanup every hour in the background."""
    while True:
        await asyncio.sleep(3600)
        try:
            deleted = cleanup_old_files()
            if deleted:
                logger.info("Cleanup: deleted %d files", len(deleted))
        except Exception as e:
            logger.error("Cleanup error: %s", e)


@asynccontextmanager
async def lifespan(app: FastAPI):
    cleanup_old_files()
    task = asyncio.create_task(_cleanup_loop())
    yield
    task.cancel()


app = FastAPI(
    title="Conform Video API",
    description="AI mosaic, auto-cut, reverse — video editing backend",
    version="0.1.0",
    lifespan=lifespan,
)

origins = [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins or ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(video.router)
app.include_router(orchestrator.router)
app.include_router(billing.router)
app.include_router(admin.router)


@app.exception_handler(FileNotFoundError)
async def file_not_found_handler(request: Request, exc: FileNotFoundError):
    return JSONResponse(status_code=404, content={"detail": str(exc)})


@app.exception_handler(RuntimeError)
async def runtime_error_handler(request: Request, exc: RuntimeError):
    return JSONResponse(status_code=500, content={"detail": str(exc)})


@app.exception_handler(Exception)
async def generic_error_handler(request: Request, exc: Exception):
    import traceback
    return JSONResponse(
        status_code=500,
        content={"detail": f"Internal error: {type(exc).__name__}: {str(exc)[:200]}"},
    )


@app.get("/health")
def health():
    return {"status": "ok"}
