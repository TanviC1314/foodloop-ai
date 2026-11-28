from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    func,
    text,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, str_enum

Quantity = Numeric(12, 3)


class ProductCategory(StrEnum):
    BAKERY = "bakery"
    DAIRY = "dairy"
    PRODUCE = "produce"
    PREPARED_MEALS = "prepared_meals"
    MEAT_FISH = "meat_fish"
    PANTRY = "pantry"
    BEVERAGES = "beverages"
    OTHER = "other"


class Unit(StrEnum):
    UNIT = "unit"
    PACK = "pack"
    KG = "kg"
    LITRE = "litre"


class StorageRequirement(StrEnum):
    AMBIENT = "ambient"
    CHILLED = "chilled"
    FROZEN = "frozen"


class MovementType(StrEnum):
    RECEIVED = "received"
    WASTE = "waste"
    ADJUSTMENT = "adjustment"
    REMOVAL = "removal"
    DONATION_RESERVED = "donation_reserved"
    DONATION_RELEASED = "donation_released"


class Product(TimestampMixin, Base):
    __tablename__ = "products"
    __table_args__ = (CheckConstraint("unit_price >= 0", name="unit_price_not_negative"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    category: Mapped[ProductCategory] = mapped_column(str_enum(ProductCategory))
    unit: Mapped[Unit] = mapped_column(str_enum(Unit))
    unit_price: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    storage: Mapped[StorageRequirement] = mapped_column(str_enum(StorageRequirement))
    is_donatable: Mapped[bool] = mapped_column(default=True, server_default=true())
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


# Names are unique per business, ignoring case; archived products free their name.
Index(
    "uq_products_business_name_active",
    Product.business_id,
    func.lower(Product.name),
    unique=True,
    postgresql_where=text("archived_at IS NULL"),
    sqlite_where=text("archived_at IS NULL"),
)


class InventoryBatch(TimestampMixin, Base):
    __tablename__ = "inventory_batches"
    __table_args__ = (
        CheckConstraint("quantity >= 0", name="quantity_not_negative"),
        CheckConstraint("expiry_date >= received_date", name="expiry_after_received"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), index=True)
    quantity: Mapped[Decimal] = mapped_column(Quantity)
    received_date: Mapped[date]
    expiry_date: Mapped[date] = mapped_column(index=True)
    removed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    product: Mapped[Product] = relationship()


class InventoryMovement(Base):
    """Append-only history of every change to a batch's quantity."""

    __tablename__ = "inventory_movements"

    id: Mapped[int] = mapped_column(primary_key=True)
    batch_id: Mapped[int] = mapped_column(ForeignKey("inventory_batches.id"), index=True)
    # Empty when the system moved the stock, for example when a listing expired.
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    movement_type: Mapped[MovementType] = mapped_column(str_enum(MovementType))
    quantity_delta: Mapped[Decimal] = mapped_column(Quantity)
    quantity_after: Mapped[Decimal] = mapped_column(Quantity)
    reason: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )

    batch: Mapped[InventoryBatch] = relationship()
