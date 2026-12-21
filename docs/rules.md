# Rules for querying the warehouse

Each rule comes with the reason, so you can tell when it applies.

1. **Write Snowflake SQL with full names.** The warehouse is Snowflake, so use Snowflake functions
   (`DATE_TRUNC`, `YEAR()`, `IFF`, `DATEADD`) and qualify every table with its schema
   (`GOLD_3.FCT_SALES`, `SILVER_3.HISTORICAL_SALES_CLEAN`).
2. **Pick the sales table by period.** `GOLD_3.FCT_SALES` only holds the daily feed for 1–5 October
   2026. For any other period, a whole month or year, or a comparison across years, use
   `SILVER_3.HISTORICAL_SALES_CLEAN` (1 Jan 2024 to 24 Nov 2026). Both tables hold 1–5 October
   2026, with different figures: never add the two together, and say which source you used.
3. **Leave out voids.** In `FCT_SALES`, lines with `TRANSACTION_TYPE = 'VOID'` were cancelled at the
   till. Count only `SALE` and `RETURN` lines.
4. **Returns are negative lines.** Quantities and amounts are negative on a return. Sum them in;
   don't filter them out unless the question asks for sales before returns.
5. **Keep currencies apart.** Amounts are in `USD` or `CAD` (the `CURRENCY` column), with no
   exchange rate in the warehouse. Group money totals by `CURRENCY` and never add USD and CAD.
6. **Use the trading date.** Filter and group sales on `BUSINESS_DATE` (or join `DATE_KEY` to
   `DIM_DATE`), never on load timestamps.
7. **Pick the right version of an item or store.** `DIM_ITEM` and `DIM_LOCN` keep history.
   - Joining `FCT_SALES` on `ITEM_KEY` / `LOCATION_KEY` gives the version true on the day of the sale.
   - To group by today's hierarchy, join on the business id with `IS_CURRENT`: `DIM_ITEM` on
     `ITEM_ID`, `DIM_LOCN` on `STORE_ID = LOCATION_ID`. Use this for `HISTORICAL_SALES_CLEAN`,
     which has no surrogate keys.
   - Never join to every version of an item or store: totals then count some sales twice.
8. **Regions by name.** `DIM_LOCN.REGION_ID` is always empty; group by `REGION_NAME`.
   Departments have ids only (`DEPT_ID`), no names.
9. **Transactions.** `FCT_SALES.TRANSACTION_ID` is empty. A transaction (basket) there is one
   `LOCATION_ID`, `WORKSTATION_ID`, `BUSINESS_DATE`, `TRANSACTION_SEQUENCE`. In
   `HISTORICAL_SALES_CLEAN` use `TRANSACTION_ID`.
10. **Inventory is incomplete.** Gold inventory has 16,083 rows a day against 17,440 in Silver: about
    1,357 rows a day are lost on the location join. Say so whenever you answer an inventory
    question from `GOLD_3`.
11. **Data runs to the last load.** Daily Gold data covers 1–5 October 2026; history runs to
    24 November 2026. A question about a later date has no data: say so.
