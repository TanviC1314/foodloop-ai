from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.api import (
    admin,
    analytics,
    auth,
    businesses,
    charities,
    claims,
    dashboard,
    donations,
    forecasts,
    inventory,
    moderation,
    notifications,
    products,
    sales,
    stock_imports,
)
from app.api.deps import DbSession, release_expired_donations, send_due_reminders
from app.core.config import get_settings
from app.core.errors import DomainError

API_PREFIX = "/api/v1"


def create_app() -> FastAPI:
    app = FastAPI(
        title="FoodLoop AI API",
        version="0.1.0",
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=get_settings().cors_origin_list,
        allow_methods=["*"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @app.exception_handler(DomainError)
    def handle_domain_error(_: Request, error: DomainError) -> JSONResponse:
        headers = {"WWW-Authenticate": "Bearer"} if error.status_code == 401 else None
        return JSONResponse(
            {"detail": error.message}, status_code=error.status_code, headers=headers
        )

    api = APIRouter(prefix=API_PREFIX)

    @api.get("/health", tags=["health"])
    def health(db: DbSession) -> dict[str, str]:
        db.execute(text("SELECT 1"))
        return {"status": "ok"}

    api.include_router(auth.router)
    api.include_router(admin.router)
    api.include_router(businesses.router)
    api.include_router(charities.router)
    # Stock held by lapsed listings is returned before it is read or changed.
    fresh = [Depends(release_expired_donations)]
    api.include_router(products.router, dependencies=fresh)
    api.include_router(stock_imports.router, dependencies=fresh)
    api.include_router(inventory.router, dependencies=fresh)
    api.include_router(donations.router, dependencies=fresh)
    api.include_router(claims.router, dependencies=fresh)
    api.include_router(dashboard.router, dependencies=fresh)
    api.include_router(analytics.router, dependencies=fresh)
    api.include_router(moderation.router, dependencies=fresh)
    api.include_router(sales.router)
    due = [*fresh, Depends(send_due_reminders)]
    api.include_router(notifications.router, dependencies=due)
    api.include_router(forecasts.router, dependencies=fresh)
    app.include_router(api)
    return app


app = create_app()
