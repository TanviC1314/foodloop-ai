from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session, contains_eager

from app.core import clock
from app.core.errors import NotFoundError
from app.models.business import Business
from app.models.inventory import Product
from app.models.sales import Sale, SalesImport
from app.models.user import User
from app.services import import_common, product_service
from app.services.csv_common import Issue, IssueKind
from app.services.sales_csv import SaleRow, parse_sales_csv


def import_sales(
    db: Session, business: Business, user: User, filename: str, content: bytes
) -> SalesImport:
    """Save every valid, new row and a report of the rest, in one transaction.

    Imports are history: they do not change current stock.
    """
    import_common.lock_imports(db, business)
    products = {p.name.lower(): p.id for p in product_service.list_products(db, business)}
    parsed = parse_sales_csv(content, products, clock.today())

    recorded = _recorded_quantities(db, parsed.rows)
    new_rows: list[SaleRow] = []
    issues = list(parsed.issues)
    for row in parsed.rows:
        existing = recorded.get((row.product_id, row.sale_date))
        if existing is None:
            new_rows.append(row)
        else:
            issues.append(
                Issue(
                    row.row,
                    IssueKind.DUPLICATE,
                    f"Sales for '{row.product_name}' on {row.sale_date} are already recorded "
                    f"({existing.normalize():f}); the saved value was kept",
                )
            )

    sales_import = SalesImport(
        **import_common.report_fields(
            business,
            user,
            filename,
            parsed.rows_total,
            len(new_rows),
            issues,
            parsed.ignored_columns,
        )
    )
    db.add(sales_import)
    db.flush()
    db.add_all(
        Sale(
            product_id=row.product_id,
            import_id=sales_import.id,
            sale_date=row.sale_date,
            quantity=row.quantity,
            unit_price=row.unit_price,
            sold_out=row.sold_out,
        )
        for row in new_rows
    )
    db.commit()
    return sales_import


def list_imports(db: Session, business: Business) -> list[SalesImport]:
    return import_common.list_imports(db, SalesImport, business)


def get_import(db: Session, business: Business, import_id: int) -> SalesImport:
    return import_common.get_import(db, SalesImport, business, import_id)


def list_sales(
    db: Session, business: Business, product_id: int | None = None, limit: int = 100
) -> list[Sale]:
    """Most recent days first."""
    query = (
        select(Sale)
        .join(Sale.product)
        .options(contains_eager(Sale.product))
        .where(Product.business_id == business.id)
        .order_by(Sale.sale_date.desc(), Product.name, Sale.id)
        .limit(limit)
    )
    if product_id is not None:
        query = query.where(Sale.product_id == product_id)
    return list(db.scalars(query))


def set_sold_out(db: Session, business: Business, sale_id: int, sold_out: bool) -> Sale:
    """Say whether stock ran out on a day already recorded."""
    sale = db.scalar(
        select(Sale)
        .join(Sale.product)
        .options(contains_eager(Sale.product))
        .where(Sale.id == sale_id, Product.business_id == business.id)
    )
    if sale is None:
        raise NotFoundError("Sale not found")
    sale.sold_out = sold_out
    db.commit()
    return sale


def _recorded_quantities(db: Session, rows: list[SaleRow]) -> dict[tuple, Decimal]:
    if not rows:
        return {}
    dates = [row.sale_date for row in rows]
    query = select(Sale.product_id, Sale.sale_date, Sale.quantity).where(
        Sale.product_id.in_({row.product_id for row in rows}),
        Sale.sale_date.between(min(dates), max(dates)),
    )
    return {(product_id, day): quantity for product_id, day, quantity in db.execute(query)}
