import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.config import get_settings
from app.routers import admin, auth, pathways, users

APP_VERSION = "3.2.0"

settings = get_settings()

# httpx logs every request URL at INFO, and YouTube URLs carry the API key.
logging.getLogger("httpx").setLevel(logging.WARNING)

app = FastAPI(
    title="Itera API",
    description="Personalized AI learning roadmap generator",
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

# Include routers
app.include_router(auth.router)
app.include_router(users.router)
app.include_router(admin.router)
app.include_router(pathways.router)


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
