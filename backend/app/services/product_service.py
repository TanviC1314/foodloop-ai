from sqlalchemy import exists, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError
from app.models.business import Business
from app.models.donation import ACTIVE_STATUSES, DonationListing
from app.models.inventory import InventoryBatch, Product
from app.models.sales import Sale
from app.schemas.inventory import ProductRequest


def list_products(db: Session, business: Business) -> list[Product]:
    query = (
        select(Product)
        .where(Product.business_id == business.id, Product.archived_at.is_(None))
        .order_by(func.lower(Product.name))
    )
    return list(db.scalars(query))


def get_product(db: Session, business: Business, product_id: int, *, lock: bool = False) -> Product:
    query = select(Product).where(
        Product.id == product_id,
        Product.business_id == business.id,
        Product.archived_at.is_(None),
    )
    if lock:
        query = query.with_for_update()
    product = db.scalar(query)
    if product is None:
        raise NotFoundError("Product not found")
    return product


def create_product(db: Session, business: Business, data: ProductRequest) -> Product:
    product = Product(business_id=business.id, **data.model_dump())
    db.add(product)
    _commit_unique_name(db)
    return product


def update_product(
    db: Session, business: Business, product_id: int, data: ProductRequest
) -> Product:
    product = get_product(db, business, product_id, lock=True)
    has_history = db.scalar(
        select(
            or_(
                exists().where(InventoryBatch.product_id == product.id),
                exists().where(Sale.product_id == product.id),
            )
        )
    )
    if data.unit != product.unit and has_history:
        raise ConflictError("The unit cannot change once stock or sales have been recorded")
    # A charity may already be relying on how the listed food is described.
    safety_fields = ("category", "storage", "is_donatable")
    changed = any(getattr(data, name) != getattr(product, name) for name in safety_fields)
    if changed and _has_active_listing(db, product):
        raise ConflictError("Cancel this product's donation listings before changing that")
    for field, value in data.model_dump().items():
        setattr(product, field, value)
    _commit_unique_name(db)
    return product


def archive_product(db: Session, business: Business, product_id: int) -> None:
    product = get_product(db, business, product_id, lock=True)
    has_stock = db.scalar(
        select(
            exists().where(
                InventoryBatch.product_id == product.id,
                InventoryBatch.removed_at.is_(None),
                InventoryBatch.quantity > 0,
            )
        )
    )
    if has_stock:
        raise ConflictError("Remove or write off the remaining stock before deleting this product")
    if _has_active_listing(db, product):
        raise ConflictError("Cancel this product's donation listings before deleting it")
    product.archived_at = func.now()
    db.commit()


def _has_active_listing(db: Session, product: Product) -> bool:
    listings = (
        select(DonationListing.id)
        .join(DonationListing.batch)
        .where(
            InventoryBatch.product_id == product.id,
            DonationListing.status.in_(ACTIVE_STATUSES),
        )
    )
    return db.scalar(select(listings.exists()))


def _commit_unique_name(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise ConflictError("A product with this name already exists") from error
