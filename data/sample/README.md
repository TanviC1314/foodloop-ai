# Sample data

**Everything here is synthetic.** It was made up to test the software and describes no
real business. Do not use it to draw conclusions about food sales or waste.

| File | Contents |
|---|---|
| `sales_synthetic.csv` | 56 days of daily sales for four products (6 Sep to 31 Oct 2026), with a weekday pattern and random noise |
| `sales_with_errors.csv` | Ten rows, most of them deliberately wrong, to show the import report |

## Using the files

Imports only accept products that already exist, so add these first under **Products**:

| Name | Category | Unit | Price | Storage |
|---|---|---|---|---|
| Butter croissant | Bakery | Unit | 2.50 | Ambient |
| Sourdough loaf | Bakery | Unit | 4.80 | Ambient |
| Chicken sandwich | Prepared meals | Unit | 4.20 | Chilled |
| Greek yoghurt | Dairy | Unit | 1.40 | Chilled |

Then upload `sales_synthetic.csv` (224 rows imported), followed by
`sales_with_errors.csv` (2 imported, 2 duplicates skipped, 6 rejected).

These files are fixed test fixtures. For longer or more recent synthetic histories use the
generator, `python -m app.ml.synthetic --help`, from the `backend` folder.

## CSV format

| Column | Required | Rule |
|---|---|---|
| `date` | yes | `YYYY-MM-DD`, not in the future |
| `product_name` | yes | An existing product; case is ignored |
| `quantity_sold` | yes | Total for that day in the product's unit; zero or more |
| `unit_price` | no | Price charged per unit |

UTF-8, comma-separated, at most 2 MB and 20,000 rows. One row per product per day.
Other columns are ignored.
