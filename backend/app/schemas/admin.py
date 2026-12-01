from datetime import datetime

from app.models.audit import AuditAction
from app.models.charity import VerificationStatus
from app.schemas.common import LongText, RequestModel, ResponseModel


class RejectRequest(RequestModel):
    reason: LongText


class AdminCharityResponse(ResponseModel):
    id: int
    name: str
    registration_number: str | None
    address: str
    city: str
    contact_name: str
    contact_email: str
    registered_at: datetime
    status: VerificationStatus
    note: str | None
    decided_at: datetime | None
    holding: int  # accepted donations not yet collected
    same_number: int  # other accounts that gave the same registration number


class AuditLogResponse(ResponseModel):
    id: int
    actor_name: str
    action: AuditAction
    target_type: str
    target_id: int
    detail: str
    created_at: datetime
