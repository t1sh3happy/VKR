from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routers import auth, surveys, incidents, rotations, analytics
from app.dashboard import dashboard_router
from app.core.config import get_settings

settings = get_settings()

def create_app() -> FastAPI:
    app = FastAPI(
        title="Team Feedback System",
        description="Система автоматизации сбора обратной связи",
        version="1.0.0",
        docs_url="/docs" if settings.debug else None,
        redoc_url="/redoc" if settings.debug else None,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(auth.router)
    app.include_router(surveys.router)
    app.include_router(incidents.router)
    app.include_router(rotations.router)
    app.include_router(analytics.router)

    app.include_router(dashboard_router)

    @app.get("/health")
    async def health():
        return {"status": "ok"}

    return app
