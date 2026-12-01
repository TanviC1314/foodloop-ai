"""Saved forecast runs. A run is a snapshot: later sales or stock changes do not alter it."""

from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import JSON, DateTime, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.ml.surplus import Action
from app.models.base import Base, str_enum
from app.models.inventory import Product, Quantity


class ForecastStatus(StrEnum):
    OK = "ok"
    INSUFFICIENT_HISTORY = "insufficient_history"


class ForecastRun(Base):
    __tablename__ = "forecast_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id"), index=True)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    as_of: Mapped[date]
    horizon_days: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    forecasts: Mapped[list["Forecast"]] = relationship(
        cascade="all, delete-orphan", order_by="Forecast.id"
    )


class Forecast(Base):
    """One product within a run."""

    __tablename__ = "forecasts"
    __table_args__ = (UniqueConstraint("run_id", "product_id", name="uq_forecasts_run_product"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("forecast_runs.id", ondelete="CASCADE"))
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), index=True)
    status: Mapped[ForecastStatus] = mapped_column(str_enum(ForecastStatus))
    model_name: Mapped[str | None] = mapped_column(String(40))
    history_days: Mapped[int]
    last_sale_date: Mapped[date | None]
    mae: Mapped[float | None]
    rmse: Mapped[float | None]
    bias: Mapped[float | None]
    predicted_demand: Mapped[Decimal | None] = mapped_column(Quantity)
    stock_quantity: Mapped[Decimal] = mapped_column(Quantity)
    predicted_surplus: Mapped[Decimal | None] = mapped_column(Quantity)
    daily_demand: Mapped[list[dict]] = mapped_column(JSON)
    # Every model's backtest error for this product, best first. Empty for runs made before
    # models were compared, and when there was too little history to backtest.
    model_scores: Mapped[list[dict]] = mapped_column(JSON, server_default="[]")
    notes: Mapped[list[str]] = mapped_column(JSON)

    product: Mapped[Product] = relationship()
    batches: Mapped[list["ForecastBatch"]] = relationship(
        cascade="all, delete-orphan", order_by="ForecastBatch.id"
    )


class ForecastBatch(Base):
    """The outlook for one stock batch, as it was when the run was made."""

    __tablename__ = "forecast_batches"

    id: Mapped[int] = mapped_column(primary_key=True)
    forecast_id: Mapped[int] = mapped_column(
        ForeignKey("forecasts.id", ondelete="CASCADE"), index=True
    )
    batch_id: Mapped[int] = mapped_column(ForeignKey("inventory_batches.id"), index=True)
    quantity: Mapped[Decimal] = mapped_column(Quantity)
    expiry_date: Mapped[date]
    predicted_surplus: Mapped[Decimal | None] = mapped_column(Quantity)
    action: Mapped[Action] = mapped_column(str_enum(Action))
    reason: Mapped[str] = mapped_column(String(255))
