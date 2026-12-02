from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import CurrentAdmin, CurrentBusiness, DbSession
from app.schemas.analytics import DonationAnalytics
from app.services import analytics_service

router = APIRouter(tags=["analytics"])

# Leave it out for all time.
Days = Annotated[int | None, Query(ge=1, le=3650)]


@router.get("/analytics/donations", response_model=DonationAnalytics)
def business_donations(
    db: DbSession, business: CurrentBusiness, days: Days = None
) -> DonationAnalytics:
    return analytics_service.for_business(db, business, days)


@router.get("/admin/analytics/donations", response_model=DonationAnalytics)
def platform_donations(db: DbSession, _: CurrentAdmin, days: Days = None) -> DonationAnalytics:
    return analytics_service.for_platform(db, days)
