from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class ImportReportMixin:
    """One uploaded CSV file and what happened to each of its rows."""

    id: Mapped[int] = mapped_column(primary_key=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id"), index=True)
    uploaded_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    filename: Mapped[str] = mapped_column(String(255))
    rows_total: Mapped[int]
    rows_imported: Mapped[int]
    rows_duplicate: Mapped[int]
    rows_rejected: Mapped[int]
    ignored_columns: Mapped[list[str]] = mapped_column(JSON)
    issues: Mapped[list[dict]] = mapped_column(JSON)
    issues_truncated: Mapped[bool]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class StockImport(ImportReportMixin, Base):
    __tablename__ = "stock_imports"

    products_created: Mapped[list[str]] = mapped_column(JSON)
