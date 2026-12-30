"""Connect stored sales and stock to the forecasting code in `app.ml`."""

from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core import clock
from app.core.errors import NotFoundError
from app.ml.forecasting import MIN_HISTORY_DAYS, forecast_demand
from app.ml.surplus import Batch, assess_batches, should_order_less
from app.models.business import Business
from app.models.forecast import Forecast, ForecastBatch, ForecastRun, ForecastStatus
from app.models.inventory import InventoryBatch, Product, Unit
from app.models.sales import Sale
from app.models.user import User
from app.services import inventory_service, product_service

HISTORY_WINDOW_DAYS = 365
STALE_AFTER_DAYS = 14
COVERAGE_WINDOW_DAYS = 28
MIN_COVERED_DAYS = 21
_WHOLE_UNITS = {Unit.UNIT, Unit.PACK}


def run_forecast(db: Session, business: Business, user: User, horizon_days: int) -> ForecastRun:
    """Forecast every product that has sales or stock, and save the result."""
    today = clock.today()
    days = [today + timedelta(days=offset) for offset in range(horizon_days)]
    history, sold_out = _sales_history(db, business, today)
    stock: dict[int, list[InventoryBatch]] = defaultdict(list)
    for batch in inventory_service.list_batches(db, business):
        stock[batch.product_id].append(batch)

    run = ForecastRun(
        business_id=business.id, created_by=user.id, as_of=today, horizon_days=horizon_days
    )
    for product in product_service.list_products(db, business):
        if product.id in history or product.id in stock:
            run.forecasts.append(
                _forecast_product(
                    product,
                    history.get(product.id, {}),
                    sold_out.get(product.id, set()),
                    stock[product.id],
                    days,
                )
            )
    db.add(run)
    db.commit()
    return get_run(db, business, run.id)


def latest_run(db: Session, business: Business) -> ForecastRun:
    run_id = db.scalar(
        select(ForecastRun.id)
        .where(ForecastRun.business_id == business.id)
        .order_by(ForecastRun.id.desc())
        .limit(1)
    )
    if run_id is None:
        raise NotFoundError("No forecast has been run yet")
    return get_run(db, business, run_id)


def get_run(db: Session, business: Business, run_id: int) -> ForecastRun:
    run = db.scalar(
        select(ForecastRun)
        .where(ForecastRun.id == run_id, ForecastRun.business_id == business.id)
        .options(
            selectinload(ForecastRun.forecasts).selectinload(Forecast.product),
            selectinload(ForecastRun.forecasts).selectinload(Forecast.batches),
        )
        # Read stored values, so a new run looks exactly as it will when read again.
        .execution_options(populate_existing=True)
    )
    if run is None:
        raise NotFoundError("Forecast not found")
    return run


def _sales_history(
    db: Session, business: Business, today: date
) -> tuple[dict[int, dict[date, float]], dict[int, set[date]]]:
    """Daily sales per product, and the days each sold out. Today is left out: it is not over."""
    query = (
        select(Sale.product_id, Sale.sale_date, Sale.quantity, Sale.sold_out)
        .join(Sale.product)
        .where(
            Product.business_id == business.id,
            Sale.sale_date >= today - timedelta(days=HISTORY_WINDOW_DAYS),
            Sale.sale_date < today,
        )
    )
    history: dict[int, dict[date, float]] = defaultdict(dict)
    sold_out: dict[int, set[date]] = defaultdict(set)
    for product_id, sale_date, quantity, ran_out in db.execute(query):
        history[product_id][sale_date] = float(quantity)
        if ran_out:
            sold_out[product_id].add(sale_date)
    return history, sold_out


def _forecast_product(
    product: Product,
    sales: dict[date, float],
    sold_out: set[date],
    batches: list[InventoryBatch],
    days: list[date],
) -> Forecast:
    today = days[0]
    series = pd.Series(
        list(sales.values()), index=pd.DatetimeIndex(list(sales.keys())), dtype=float
    )
    capped = pd.DatetimeIndex(sorted(sold_out))
    result = forecast_demand(series, pd.DatetimeIndex(days), capped)
    demand = None if result is None else dict(zip(days, map(float, result.daily), strict=True))

    outlooks = assess_batches(
        [Batch(b.id, float(b.quantity), b.expiry_date) for b in batches],
        demand,
        today,
        donatable=product.is_donatable,
        whole_units=product.unit in _WHOLE_UNITS,
    )
    surpluses = [o.surplus for o in outlooks if o.surplus is not None]

    notes = _data_notes(sales, today)
    if result is None:
        notes.insert(
            0, f"Needs at least {MIN_HISTORY_DAYS} days of sales; {len(sales)} recorded so far."
        )
    elif result.metrics is None:
        notes.append("Too little history to measure how accurate this forecast is.")
    if result and sold_out:
        notes.append(
            f"{len(sold_out)} days are marked sold out: demand on them is estimated from "
            "similar days, because sales stop when stock runs out."
        )
    if should_order_less(outlooks):
        notes.append("Consider ordering or making less: much of this stock is predicted unsold.")

    metrics = result.metrics if result else None
    return Forecast(
        product_id=product.id,
        status=ForecastStatus.OK if result else ForecastStatus.INSUFFICIENT_HISTORY,
        model_name=result.model if result else None,
        history_days=len(sales),
        last_sale_date=max(sales, default=None),
        mae=metrics.mae if metrics else None,
        rmse=metrics.rmse if metrics else None,
        bias=metrics.bias if metrics else None,
        predicted_demand=_decimal(sum(demand.values())) if demand else None,
        stock_quantity=sum((b.quantity for b in batches), Decimal(0)),
        # Without a forecast the surplus is unknown, which is not the same as zero.
        predicted_surplus=_decimal(sum(surpluses)) if result else None,
        model_scores=[
            {
                "model": name,
                "mae": round(m.mae, 4),
                "rmse": round(m.rmse, 4),
                "bias": round(m.bias, 4),
                "observations": m.observations,
            }
            for name, m in (result.scores if result else {}).items()
        ],
        daily_demand=[
            {"date": day.isoformat(), "quantity": round(quantity, 3)}
            for day, quantity in (demand or {}).items()
        ],
        notes=notes,
        batches=[
            ForecastBatch(
                batch_id=o.batch.id,
                quantity=_decimal(o.batch.quantity),
                expiry_date=o.batch.expiry_date,
                predicted_surplus=None if o.surplus is None else _decimal(o.surplus),
                action=o.action,
                reason=o.reason,
            )
            for o in outlooks
        ],
    )


def _data_notes(sales: dict[date, float], today: date) -> list[str]:
    """Warnings about the history a forecast rests on."""
    if not sales:
        return []
    notes = []
    last = max(sales)
    age = (today - last).days
    if age > STALE_AFTER_DAYS:
        notes.append(f"The latest recorded sale is {age} days old. Import newer sales.")
    first_expected = max(min(sales), last - timedelta(days=COVERAGE_WINDOW_DAYS - 1))
    expected = (last - first_expected).days + 1
    recorded = sum(day >= first_expected for day in sales)
    if expected >= COVERAGE_WINDOW_DAYS and recorded < MIN_COVERED_DAYS:
        notes.append(
            f"Only {recorded} of the last {expected} days have sales recorded. "
            "Record 0 for days with no sales."
        )
    return notes


def _decimal(value: float) -> Decimal:
    return Decimal(str(round(value, 3)))
