from fastapi import APIRouter

from app.api.deps import CurrentBusiness, DbSession
from app.schemas.dashboard import DashboardResponse
from app.services import dashboard_service

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("", response_model=DashboardResponse)
def get_dashboard(db: DbSession, business: CurrentBusiness) -> DashboardResponse:
    return dashboard_service.build_dashboard(db, business)
