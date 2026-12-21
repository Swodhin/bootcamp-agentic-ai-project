# Metric definitions

Use these formulas exactly, over `SALE` and `RETURN` lines (never `VOID`), grouped by `CURRENCY`.
Each definition sits on one line.

## Base measures
- **Gross Sales**: sum of `EXTENDED_AMOUNT`.
- **Discount**: sum of `DISCOUNT_AMOUNT`.
- **Net Sales**: sum of `NET_AMOUNT` (gross minus discount, returns included, tax excluded).
- **Tax**: sum of `TAX_AMOUNT`; not part of any sales figure.
- **Units**: sum of `QUANTITY`.
- **Returns**: Net Sales on `RETURN` lines only (a negative number).
- **Transaction count**: count of distinct transactions (see rules.md for how to identify one).
- **Active Locations**: count of distinct `LOCATION_ID` with non-zero Net Sales in the period.

## Derived measures
- **ABV** (Average Basket Value): Net Sales ÷ Transaction count.
- **UPT** (Units per Transaction): Units ÷ Transaction count.
- **ASP** (Average Selling Price): Net Sales ÷ Units.
- **Discount %**: Discount ÷ Gross Sales × 100.
- **Return rate %**: −Returns ÷ Net Sales on `SALE` lines × 100.
- **Sales per Location**: Net Sales ÷ Active Locations.
- **Contribution %**: a row's Net Sales ÷ Net Sales of all rows × 100.

## Prior year
- **PY**: the same metric for the same dates one year earlier (from `HISTORICAL_SALES_CLEAN`).
- **YoY**: this year minus PY.
- **YoY %**: YoY ÷ PY × 100.
- **Like for Like**: for a period still in progress, compare only the days that have data this year.

## Inventory
- **Stock on hand**: sum of `STOCK_ON_HAND` for one `SNAPSHOT_DATE`; never add snapshots across days.
- **Out of stock**: item-store rows with `STOCK_ON_HAND <= 0` on that day.

## Not available
- **Profit, margin, cost**: there are no cost columns, so these can't be computed.
- **Customer metrics**: there is no customer table, and `CUSTOMER_SEGMENT` is empty.
