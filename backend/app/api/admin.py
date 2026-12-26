"""Administrator screens: who may receive donations, and the record of those decisions."""

from fastapi import APIRouter, Query

from app.api.deps import CurrentAdmin, DbSession
from app.models.charity import VerificationStatus
from app.schemas.admin import AdminCharityResponse, AuditLogResponse, RejectRequest
from app.services import audit_service, verification_service
from app.services.verification_service import CharityCase

router = APIRouter(prefix="/admin", tags=["admin"])


def _view(case: CharityCase) -> AdminCharityResponse:
    charity = case.charity
    return AdminCharityResponse(
        id=charity.id,
        name=charity.name,
        registration_number=charity.registration_number,
        address=charity.address,
        city=charity.city,
        contact_name=case.user.full_name,
        contact_email=case.user.email,
        registered_at=charity.created_at,
        status=charity.verification_status,
        note=charity.verification_note,
        decided_at=charity.verification_decided_at,
        holding=case.holding,
        same_number=case.same_number,
    )


@router.get("/charities", response_model=list[AdminCharityResponse])
def list_charities(
    db: DbSession,
    admin: CurrentAdmin,
    status: VerificationStatus | None = Query(None, description="All, if not given"),
) -> list[AdminCharityResponse]:
    return [_view(case) for case in verification_service.list_cases(db, status)]


@router.post("/charities/{charity_id}/verify", response_model=AdminCharityResponse)
def verify_charity(charity_id: int, db: DbSession, admin: CurrentAdmin) -> AdminCharityResponse:
    return _view(verification_service.verify(db, admin, charity_id))


@router.post("/charities/{charity_id}/reject", response_model=AdminCharityResponse)
def reject_charity(
    charity_id: int, data: RejectRequest, db: DbSession, admin: CurrentAdmin
) -> AdminCharityResponse:
    """Refuse a charity, or withdraw its verification. It keeps donations it already holds."""
    return _view(verification_service.reject(db, admin, charity_id, data.reason))


@router.get("/audit-log", response_model=list[AuditLogResponse])
def audit_log(
    db: DbSession, admin: CurrentAdmin, limit: int = Query(100, ge=1, le=500)
) -> list[AuditLogResponse]:
    return [
        AuditLogResponse(
            id=entry.id,
            actor_name=entry.actor.full_name,
            action=entry.action,
            target_type=entry.target_type,
            target_id=entry.target_id,
            detail=entry.detail,
            created_at=entry.created_at,
        )
        for entry in audit_service.list_log(db, limit)
    ]
