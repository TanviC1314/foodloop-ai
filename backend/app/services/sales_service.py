from dataclasses import asdict
from decimal import Decimal
from pathlib import PurePosixPath

from sqlalchemy import select
from sqlalchemy.orm import Session, contains_eager

from app.core import clock
from app.core.errors import NotFoundError
from app.models.business import Business
from app.models.inventory import Product
from app.models.sales import Sale, SalesImport
from app.models.user import User
from app.services import product_service
from app.services.sales_csv import Issue, IssueKind, SaleRow, parse_sales_csv

MAX_STORED_ISSUES = 200


def import_sales(
    db: Session, business: Business, user: User, filename: str, content: bytes
) -> SalesImport:
    """Save every valid, new row and a report of the rest, in one transaction.

    Imports are history: they do not change current stock.
    """
    # One import per business at a time, so the duplicate check below cannot race.
    db.execute(
        select(Business.id).where(Business.id == business.id).with_for_update(key_share=True)
    )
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
    issues.sort(key=lambda issue: issue.row)

    rejected = sum(issue.kind == IssueKind.ERROR for issue in issues)
    sales_import = SalesImport(
        business_id=business.id,
        uploaded_by=user.id,
        filename=_clean_filename(filename),
        rows_total=parsed.rows_total,
        rows_imported=len(new_rows),
        rows_duplicate=len(issues) - rejected,
        rows_rejected=rejected,
        ignored_columns=parsed.ignored_columns,
        issues=[asdict(issue) for issue in issues[:MAX_STORED_ISSUES]],
        issues_truncated=len(issues) > MAX_STORED_ISSUES,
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
        )
        for row in new_rows
    )
    db.commit()
    return sales_import


def list_imports(db: Session, business: Business, limit: int = 20) -> list[SalesImport]:
    query = (
        select(SalesImport)
        .where(SalesImport.business_id == business.id)
        .order_by(SalesImport.id.desc())
        .limit(limit)
    )
    return list(db.scalars(query))


def get_import(db: Session, business: Business, import_id: int) -> SalesImport:
    sales_import = db.scalar(
        select(SalesImport).where(
            SalesImport.id == import_id, SalesImport.business_id == business.id
        )
    )
    if sales_import is None:
        raise NotFoundError("Import not found")
    return sales_import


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


def _recorded_quantities(db: Session, rows: list[SaleRow]) -> dict[tuple, Decimal]:
    if not rows:
        return {}
    dates = [row.sale_date for row in rows]
    query = select(Sale.product_id, Sale.sale_date, Sale.quantity).where(
        Sale.product_id.in_({row.product_id for row in rows}),
        Sale.sale_date.between(min(dates), max(dates)),
    )
    return {(product_id, day): quantity for product_id, day, quantity in db.execute(query)}


def _clean_filename(filename: str) -> str:
    name = PurePosixPath(filename.replace("\\", "/")).name
    printable = "".join(character for character in name if character.isprintable())
    return printable[:255] or "upload.csv"
