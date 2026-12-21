"""Check the Snowflake connection: run with `docker compose exec app python db/test_snowflake.py`."""

from agent import db

print("Connecting to Snowflake...")
who = db.run(
    "SELECT CURRENT_USER() AS user_name, CURRENT_ROLE() AS role_name, "
    "CURRENT_WAREHOUSE() AS warehouse, CURRENT_DATABASE() AS database_name, CURRENT_SCHEMA() AS schema_name"
)[0]
for key, value in who.items():
    print(f"  {key:14} {value}")

print("\nGOLD_3 tables:")
for row in db.run(
    "SELECT table_name, row_count FROM information_schema.tables "
    "WHERE table_schema = 'GOLD_3' ORDER BY table_name"
):
    print(f"  {row['table_name']:28} {row['row_count']:>10,} rows")

print("\nGuardrail check (this one must be refused):")
try:
    db.run("DROP TABLE fct_sales")
except db.QueryError as error:
    print(f"  refused: {error}")
