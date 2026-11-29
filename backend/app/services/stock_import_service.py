"""Add stock from a CSV file.

An import adds new batches; it never replaces or changes what is already recorded. A row
that matches an existing batch (same product, received date and expiry date) is skipped,
so uploading a file twice cannot double the stock.
"""

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import clock
from app.core.errors import ConflictError
from app.models.business import Business
from app.models.imports import StockImport
from app.models.inventory import InventoryBatch, MovementType, Product
from app.models.user import User
from app.services import import_common, inventory_service, product_service
from app.services.csv_common import Issue, IssueKind
from app.services.stock_csv import ExistingProduct, StockRow, parse_stock_csv


def import_stock(
    db: Session, business: Business, user: User, filename: str, content: bytes
) -> StockImport:
    """Save every valid, new row and a report of the rest, in one transaction."""
    import_common.lock_imports(db, business)
    products = {p.name.lower(): p for p in product_service.list_products(db, business)}
    parsed = parse_stock_csv(
        content,
        {key: ExistingProduct(p.id, p.unit, p.storage) for key, p in products.items()},
        clock.today(),
    )

    recorded = _recorded_batches(db, [p.id for p in products.values()])
    new_rows: list[StockRow] = []
    issues = list(parsed.issues)
    for row in parsed.rows:
        product = products.get(row.product_key)
        if product and (product.id, row.received_date, row.expiry_date) in recorded:
            issues.append(
                Issue(
                    row.row,
                    IssueKind.DUPLICATE,
                    f"Stock of '{row.product_name}' received {row.received_date}, expiring "
                    f"{row.expiry_date}, is already recorded; it was not added again",
                )
            )
        else:
            new_rows.append(row)

    created = []
    for key, details in parsed.new_products.items():
        product = Product(
            business_id=business.id,
            name=details.name,
            category=details.category,
            unit=details.unit,
            unit_price=details.unit_price,
            storage=details.storage,
            is_donatable=details.is_donatable,
        )
        db.add(product)
        products[key] = product
        created.append(details.name)
    try:
        db.flush()
    except IntegrityError as error:
        db.rollback()
        raise ConflictError("A product was added while importing. Upload again.") from error

    for row in new_rows:
        batch = InventoryBatch(
            product=products[row.product_key],
            quantity=0,
            received_date=row.received_date,
            expiry_date=row.expiry_date,
        )
        db.add(batch)
        db.flush()
        inventory_service.apply_movement(
            db, batch, user.id, MovementType.RECEIVED, row.quantity, "Imported from CSV"
        )

    record = StockImport(
        **import_common.report_fields(
            business,
            user,
            filename,
            parsed.rows_total,
            len(new_rows),
            issues,
            parsed.ignored_columns,
        ),
        products_created=created,
    )
    db.add(record)
    db.commit()
    return record


def _recorded_batches(db: Session, product_ids: list[int]) -> set[tuple]:
    """Batches already known. A removed batch was a mistake or is gone, so it does not count."""
    if not product_ids:
        return set()
    query = select(
        InventoryBatch.product_id, InventoryBatch.received_date, InventoryBatch.expiry_date
    ).where(InventoryBatch.product_id.in_(product_ids), InventoryBatch.removed_at.is_(None))
    return {tuple(row) for row in db.execute(query)}
