from fastapi import APIRouter, status

from app.api.deps import CurrentBusiness, CurrentOwner, DbSession
from app.ml.surplus import Action
from app.models.forecast import Forecast, ForecastRun
from app.schemas.forecast import (
    BatchOutlookResponse,
    ForecastRequest,
    ForecastRunResponse,
    ProductForecastResponse,
)
from app.services import forecast_service

router = APIRouter(prefix="/forecasts", tags=["forecasts"])

_URGENCY = (Action.DONATE, Action.REMOVE, Action.REVIEW, Action.MARKDOWN, Action.NONE)


def _urgency(forecast: Forecast) -> tuple[int, str]:
    """Products needing action come first."""
    ranks = [_URGENCY.index(batch.action) for batch in forecast.batches]
    return min(ranks, default=len(_URGENCY)), forecast.product.name.lower()


def _product_response(forecast: Forecast) -> ProductForecastResponse:
    fields = {
        name: getattr(forecast, name)
        for name in ProductForecastResponse.model_fields
        if name not in {"product_name", "unit", "batches"}
    }
    return ProductForecastResponse(
        **fields,
        product_name=forecast.product.name,
        unit=forecast.product.unit,
        batches=[BatchOutlookResponse.model_validate(batch) for batch in forecast.batches],
    )


def _run_response(run: ForecastRun) -> ForecastRunResponse:
    return ForecastRunResponse(
        id=run.id,
        as_of=run.as_of,
        horizon_days=run.horizon_days,
        created_at=run.created_at,
        products=[_product_response(f) for f in sorted(run.forecasts, key=_urgency)],
    )


@router.post("", response_model=ForecastRunResponse, status_code=status.HTTP_201_CREATED)
def run_forecast(
    data: ForecastRequest, db: DbSession, business: CurrentBusiness, user: CurrentOwner
) -> ForecastRunResponse:
    """Forecast demand and surplus from the current sales history and stock."""
    return _run_response(forecast_service.run_forecast(db, business, user, data.horizon_days))


@router.get("/latest", response_model=ForecastRunResponse)
def latest_forecast(db: DbSession, business: CurrentBusiness) -> ForecastRunResponse:
    return _run_response(forecast_service.latest_run(db, business))


@router.get("/{run_id}", response_model=ForecastRunResponse)
def get_forecast(run_id: int, db: DbSession, business: CurrentBusiness) -> ForecastRunResponse:
    return _run_response(forecast_service.get_run(db, business, run_id))
