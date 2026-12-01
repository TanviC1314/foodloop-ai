from datetime import date, datetime
from decimal import Decimal

from pydantic import Field

from app.ml.surplus import Action
from app.models.forecast import ForecastStatus
from app.models.inventory import Unit
from app.schemas.common import RequestModel, ResponseModel


class ForecastRequest(RequestModel):
    horizon_days: int = Field(default=7, ge=1, le=14)


class DailyDemandResponse(ResponseModel):
    date: date
    quantity: float


class BatchOutlookResponse(ResponseModel):
    batch_id: int
    quantity: Decimal
    expiry_date: date
    predicted_surplus: Decimal | None
    action: Action
    reason: str


class ModelScoreResponse(ResponseModel):
    model: str
    mae: float
    rmse: float
    bias: float
    observations: int


class ProductForecastResponse(ResponseModel):
    product_id: int
    product_name: str
    unit: Unit
    status: ForecastStatus
    model_name: str | None
    history_days: int
    last_sale_date: date | None
    mae: float | None
    rmse: float | None
    bias: float | None
    model_scores: list[ModelScoreResponse]
    predicted_demand: Decimal | None
    stock_quantity: Decimal
    predicted_surplus: Decimal | None
    daily_demand: list[DailyDemandResponse]
    notes: list[str]
    batches: list[BatchOutlookResponse]


class ForecastRunResponse(ResponseModel):
    id: int
    as_of: date
    horizon_days: int
    created_at: datetime
    products: list[ProductForecastResponse]
