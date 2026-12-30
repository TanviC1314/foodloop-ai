from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Numeric,
    UniqueConstraint,
    false,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base
from app.models.imports import ImportReportMixin
from app.models.inventory import Product, Quantity


class SalesImport(ImportReportMixin, Base):
    __tablename__ = "sales_imports"


class Sale(Base):
    """Total quantity of one product sold on one day."""

    __tablename__ = "sales"
    __table_args__ = (
        UniqueConstraint("product_id", "sale_date", name="uq_sales_product_id_sale_date"),
        CheckConstraint("quantity >= 0", name="quantity_not_negative"),
        CheckConstraint("unit_price >= 0", name="unit_price_not_negative"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    import_id: Mapped[int] = mapped_column(ForeignKey("sales_imports.id"), index=True)
    sale_date: Mapped[date] = mapped_column(index=True)
    quantity: Mapped[Decimal] = mapped_column(Quantity)
    unit_price: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    # Stock ran out, so more might have been sold.
    sold_out: Mapped[bool] = mapped_column(default=False, server_default=false())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    product: Mapped[Product] = relationship()
