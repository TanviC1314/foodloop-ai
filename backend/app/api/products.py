from fastapi import APIRouter, status

from app.api.deps import CurrentBusiness, DbSession
from app.models.inventory import Product
from app.schemas.inventory import ProductRequest, ProductResponse
from app.services import product_service

router = APIRouter(prefix="/products", tags=["products"])


@router.get("", response_model=list[ProductResponse])
def list_products(db: DbSession, business: CurrentBusiness) -> list[Product]:
    return product_service.list_products(db, business)


@router.post("", response_model=ProductResponse, status_code=status.HTTP_201_CREATED)
def create_product(data: ProductRequest, db: DbSession, business: CurrentBusiness) -> Product:
    return product_service.create_product(db, business, data)


@router.put("/{product_id}", response_model=ProductResponse)
def update_product(
    product_id: int, data: ProductRequest, db: DbSession, business: CurrentBusiness
) -> Product:
    return product_service.update_product(db, business, product_id, data)


@router.delete("/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_product(product_id: int, db: DbSession, business: CurrentBusiness) -> None:
    product_service.archive_product(db, business, product_id)
