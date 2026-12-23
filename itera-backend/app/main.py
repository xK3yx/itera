import asyncio
import logging
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from app import jobs
from app.config import get_settings
from app.routers import admin, auth, guide, pathways, progress, users

APP_VERSION = "4.0.0"

settings = get_settings()

# httpx logs every request URL at INFO, and YouTube URLs carry the API key.
logging.getLogger("httpx").setLevel(logging.WARNING)



@asynccontextmanager
async def lifespan(_: FastAPI):
    task = asyncio.create_task(jobs.daily_loop()) if settings.run_jobs else None
    yield
    if task:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


app = FastAPI(
    lifespan=lifespan,
    title="Itera API",
    description="Learning pathways, recall and review",
    version=APP_VERSION,
    docs_url="/docs",
    redoc_url="/redoc"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(RequestValidationError)
async def without_the_input(request: Request, error: RequestValidationError):
    """FastAPI's answer repeats what was sent, which here can be a password or a recovery code."""
    stripped = [{key: value for key, value in e.items() if key != "input"} for e in error.errors()]
    return await request_validation_exception_handler(request, RequestValidationError(stripped))


# Include routers
app.include_router(auth.router)
app.include_router(users.router)
app.include_router(admin.router)
app.include_router(pathways.router)
app.include_router(progress.router)
app.include_router(guide.router)


# The site asks /api/awake: ad blockers (EasyPrivacy, so Brave too) block "onrender.com/health".
@app.get("/api/awake")
@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "app": settings.app_name,
        "version": APP_VERSION
    }


@app.get("/")
async def root():
    return {"message": f"Welcome to {settings.app_name} API v{APP_VERSION}"}
