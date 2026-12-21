# Warehouse schema

Snowflake database `RETAIL_DW`, with a Medallion layout: `BRONZE_3` (raw), `SILVER_3` (cleaned)
and `GOLD_3` (business-ready). Always write fully qualified names such as `GOLD_3.FCT_SALES`.
Read [rules.md](rules.md) before writing SQL against it.

## Which table to use

| Question about | Use |
|---|---|
| Sales on 1–5 October 2026 (the daily feed) | `GOLD_3.FCT_SALES` with the dimensions |
| Sales for any other period, a full year, trends, year-on-year | `SILVER_3.HISTORICAL_SALES_CLEAN` |
| Stock on hand, 1–5 October 2026 | `GOLD_3.FCT_INVENTORY` |
| Items and their hierarchy | `GOLD_3.DIM_ITEM` |
| Stores, districts, regions | `GOLD_3.DIM_LOCN` |
| Calendar attributes | `GOLD_3.DIM_DATE` (1 Jan 2024 to 24 Nov 2026) |

## GOLD_3.FCT_SALES
One row per transaction line from the daily feed, 1–5 October 2026 only (17,293 rows).

| Column | Meaning |
|---|---|
| `SALES_KEY` | Surrogate key of the line |
| `ITEM_KEY` | Joins `DIM_ITEM.ITEM_KEY` |
| `LOCATION_KEY` | Joins `DIM_LOCN.LOCATION_KEY` |
| `DATE_KEY` | Joins `DIM_DATE.DATE_KEY` (YYYYMMDD) |
| `LOCATION_ID` | Store number; same as `DIM_LOCN.STORE_ID` |
| `WORKSTATION_ID`, `TRANSACTION_SEQUENCE`, `LINE_SEQUENCE` | Register, transaction number and line number |
| `BUSINESS_DATE` | Trading date of the sale |
| `BEGIN_DATETIME` | When the transaction started |
| `TRANSACTION_TYPE` | `SALE`, `RETURN` or `VOID` |
| `ITEM_ID`, `ITEM_SCAN_ID` | Business item id and the scanned code |
| `QUANTITY` | Units; negative on a return |
| `UNIT_PRICE` | Price per unit |
| `EXTENDED_AMOUNT` | Price × quantity before discount; negative on a return |
| `DISCOUNT_AMOUNT` | Discount on the line |
| `TAX_AMOUNT` | Tax on the line (not part of sales) |
| `NET_AMOUNT` | Extended amount minus discount |
| `CURRENCY` | `USD` or `CAD` |
| `CASHIER_ID` | Cashier |
| `TRANSACTION_ID`, `ORDER_STATUS`, `SOURCE_SYSTEM`, `SOURCE_CHANNEL`, `CUSTOMER_SEGMENT` | Always empty in this table |
| `SOURCE_FILE`, `SOURCE_ROW_NUMBER`, `LOADED_AT` | Load lineage |

## SILVER_3.HISTORICAL_SALES_CLEAN
One row per transaction line from the XStore, NCR and OMS systems, 1 Jan 2024 to 24 Nov 2026
(about 7.6 million rows). Same money columns as `FCT_SALES`.
`SOURCE_SYSTEM` (`XSTORE`, `NCR`, `OMS`), `SOURCE_CHANNEL`, `TRANSACTION_ID`, `LINE_ID`, `LOCATION_ID`,
`BUSINESS_DATE`, `TRANSACTION_DATETIME`, `ITEM_ID`, `ITEM_SCAN_ID`, `QUANTITY`, `UNIT_PRICE`,
`EXTENDED_AMOUNT`, `DISCOUNT_AMOUNT`, `TAX_AMOUNT`, `NET_AMOUNT`, `CURRENCY`, `TRANSACTION_TYPE`
(`SALE` or `RETURN`), `ORDER_STATUS`, `CUSTOMER_SEGMENT`, `CASHIER_ID`, `SOURCE_FILE`,
`SOURCE_ROW_NUMBER`, `INGESTED_AT`.
It has no surrogate keys: join to dimensions on `ITEM_ID` and `LOCATION_ID` (= `DIM_LOCN.STORE_ID`).
Some locations in it are missing from `DIM_LOCN`.

## GOLD_3.DIM_DATE
One row per calendar day, 1 Jan 2024 to 24 Nov 2026.
`DATE_KEY` (YYYYMMDD), `FULL_DATE`, `DAY_NUMBER` (day of month), `DAY_NAME` (`Mon`…`Sun`),
`WEEK_NUMBER`, `MONTH_NUMBER`, `MONTH_NAME` (`Jan`…), `QUARTER_NUMBER`, `YEAR_NUMBER`, `IS_WEEKEND`.

## GOLD_3.DIM_ITEM
One row per item version (SCD Type 2). Only ids, no names or descriptions.
`ITEM_KEY` (surrogate), `ITEM_ID`, `ITEM_PARENT`, `ITEM_LEVEL` (1 = parent style, 2 = sellable
item), `DEPT_ID`, `CLASS_ID`, `SUBCLASS_ID`, `EFFECTIVE_FROM`, `EFFECTIVE_TO`, `IS_CURRENT`,
`CREATED_AT`, `UPDATED_AT`. Hierarchy: department → class → subclass → item. There are 13
departments, identified by number only (`20`, `30`, … `140`).

## GOLD_3.DIM_LOCN
One row per store version (SCD Type 2).
`LOCATION_KEY` (surrogate), `STORE_ID` (the business store number), `STORE_NAME`, `STORE_NAME10`,
`STORE_TYPE` (`C` company store, `F` franchise, `W` web), `CHANNEL_ID` (`STORE`, `WEB`, `WH`
warehouse), `DISTRICT_ID`, `DISTRICT_NAME`, `REGION_ID` (always empty; use `REGION_NAME`),
`REGION_NAME` (Rockies, Ontario, Mid-West, Northeast, Southeast, Ecommerce, Plains, West Coast),
`COUNTRY`, `STATE`, `CITY`, `EFFECTIVE_FROM`, `EFFECTIVE_TO`, `IS_CURRENT`, `CREATED_AT`, `UPDATED_AT`.

## GOLD_3.FCT_INVENTORY
One row per item, store and day: stock on hand, 1–5 October 2026.
`INVENTORY_KEY`, `ITEM_KEY`, `LOCATION_KEY`, `DATE_KEY`, `ITEM_ID`, `LOCATION_ID`, `SNAPSHOT_DATE`,
`STOCK_ON_HAND` (can be negative), `IS_CURRENT`, `EFFECTIVE_FROM`, `EFFECTIVE_TO`, `SOURCE_FILE`,
`SOURCE_ROW_NUMBER`, `SOURCE_ROW_ID`, `LOADED_AT`.

## GOLD_3 reporting tables
Daily pre-aggregates of `FCT_SALES`, 1–5 October 2026. Each has `BUSINESS_DATE`, `TOTAL_QUANTITY`,
`TOTAL_NET_SALES`, `TRANSACTION_LINES`, plus its grouping column:
`RPT_DAILY_SALES_ITEM` (`ITEM_ID`), `RPT_DAILY_SALES_DEPT` (`DEPT_ID`), `RPT_DAILY_SALES_STORE`
(`LOCATION_ID`), `RPT_DAILY_SALES_DISTRICT` (`DISTRICT_ID`, `DISTRICT_NAME`),
`RPT_DAILY_SALES_REGION` (`REGION_ID`, `REGION_NAME`).
`RPT_DAILY_INVENTORY`: `SNAPSHOT_DATE`, `ITEM_ID`, `LOCATION_ID`, `STOCK_ON_HAND`, `LOADED_AT`.
