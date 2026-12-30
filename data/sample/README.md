# Sample data

**Everything here is synthetic.** It was made up to test the software and describes no
real business. Do not use it to draw conclusions about food sales or waste.

| File | Contents |
|---|---|
| `stock_synthetic.csv` | Six batches of four products, dated around 1 November 2026. Creates the products |
| `sales_synthetic.csv` | 56 days of daily sales for those products (6 Sep to 31 Oct 2026), with a weekday pattern and random noise |
| `sales_with_errors.csv` | Ten rows, most of them deliberately wrong, to show the import report |
| `stock_with_errors.csv` | Eight rows for the same purpose |

## Using the files

In a new shop account, upload them in this order:

| Order | File | Screen | Saved | Duplicates | Rejected |
|---|---|---|---:|---:|---:|
| 1 | `stock_synthetic.csv` | Stock | 6 | 0 | 0 |
| 2 | `sales_synthetic.csv` | Sales | 224 | 0 | 0 |
| 3 | `sales_with_errors.csv` | Sales | 2 | 2 | 6 |
| 4 | `stock_with_errors.csv` | Stock | 1 | 2 | 5 |

The first file creates these products, so nothing needs adding by hand: Butter croissant,
Sourdough loaf, Chicken sandwich (chilled) and Greek yoghurt (chilled).

These files have fixed dates, so their stock soon shows as expired. For data that is
current today, run the generator from the `backend` folder:

```powershell
.venv\Scripts\python -m app.ml.synthetic --days 180 --out ..\synthetic_sales.csv --stock-out ..\synthetic_stock.csv
```

## Sales CSV format

| Column | Required | Rule |
|---|---|---|
| `date` | yes | `YYYY-MM-DD`, not in the future |
| `product_name` | yes | An existing product; case is ignored |
| `quantity_sold` | yes | Total for that day in the product's unit; zero or more |
| `unit_price` | no | Price charged per unit |
| `sold_out` | no | `yes` if stock ran out that day, so more might have sold; otherwise `no` or empty |

One row per product per day. A day already recorded is skipped and the saved value kept.
Sales are history only: they do not reduce stock.

## Stock CSV format

| Column | Required | Rule |
|---|---|---|
| `product_name` | yes | Case is ignored |
| `quantity` | yes | More than zero, in the product's unit |
| `received_date` | yes | `YYYY-MM-DD`, not in the future |
| `expiry_date` | yes | `YYYY-MM-DD`, not before `received_date` |
| `category` | new products | `bakery`, `dairy`, `produce`, `prepared_meals`, `meat_fish`, `pantry`, `beverages`, `other` |
| `unit` | new products | `unit`, `pack`, `kg`, `litre` |
| `unit_price` | new products | Zero or more |
| `storage` | new products | `ambient`, `chilled`, `frozen` |
| `donatable` | no | `yes` (default) or `no`; used only when creating a product |

- An import **adds** stock. It does not replace what is already recorded.
- A row matching a recorded batch (same product, received date and expiry date) is skipped,
  so uploading a file twice cannot double the stock. Two separate deliveries with the same
  dates must be combined into one row, or the second added by hand.
- A new product is created only when category, unit, price and storage are all given.
  Nothing is guessed.
- Existing products are never changed. A row whose `unit` or `storage` differs from the
  product's is rejected.

## Both formats

UTF-8, comma-separated, at most 2 MB and 20,000 rows. Other columns are ignored. Good rows
are saved even when others in the same file are not.
