-- Read-only role for the retail agent.
-- Run this yourself in a Snowflake worksheet, as ACCOUNTADMIN. The agent can't run it.

USE ROLE ACCOUNTADMIN;

-- 1. Create the role.
CREATE ROLE IF NOT EXISTS RETAIL_AGENT_RO
  COMMENT = 'Read-only access to RETAIL_DW for the retail AI agent';

-- 2. Let it run queries on the warehouse (use it, not change it).
GRANT USAGE ON WAREHOUSE RETAIL_WH TO ROLE RETAIL_AGENT_RO;

-- 3. Let it see the database and the two schemas the agent reads.
GRANT USAGE ON DATABASE RETAIL_DW TO ROLE RETAIL_AGENT_RO;
GRANT USAGE ON SCHEMA RETAIL_DW.GOLD_3   TO ROLE RETAIL_AGENT_RO;
GRANT USAGE ON SCHEMA RETAIL_DW.SILVER_3 TO ROLE RETAIL_AGENT_RO;

-- 4. Let it read every table and view there: the ones that exist now ...
GRANT SELECT ON ALL TABLES IN SCHEMA RETAIL_DW.GOLD_3   TO ROLE RETAIL_AGENT_RO;
GRANT SELECT ON ALL VIEWS  IN SCHEMA RETAIL_DW.GOLD_3   TO ROLE RETAIL_AGENT_RO;
GRANT SELECT ON ALL TABLES IN SCHEMA RETAIL_DW.SILVER_3 TO ROLE RETAIL_AGENT_RO;
GRANT SELECT ON ALL VIEWS  IN SCHEMA RETAIL_DW.SILVER_3 TO ROLE RETAIL_AGENT_RO;

-- ... and the ones created later, so a rebuilt table doesn't lose access.
GRANT SELECT ON FUTURE TABLES IN SCHEMA RETAIL_DW.GOLD_3   TO ROLE RETAIL_AGENT_RO;
GRANT SELECT ON FUTURE VIEWS  IN SCHEMA RETAIL_DW.GOLD_3   TO ROLE RETAIL_AGENT_RO;
GRANT SELECT ON FUTURE TABLES IN SCHEMA RETAIL_DW.SILVER_3 TO ROLE RETAIL_AGENT_RO;
GRANT SELECT ON FUTURE VIEWS  IN SCHEMA RETAIL_DW.SILVER_3 TO ROLE RETAIL_AGENT_RO;

-- 5. Put it under SYSADMIN (Snowflake's recommended role tree), and give it to your user.
--    The user name has a dot and lower case, so it needs double quotes.
--    If this fails, run SELECT CURRENT_USER(); and use exactly what it shows.
GRANT ROLE RETAIL_AGENT_RO TO ROLE SYSADMIN;
GRANT ROLE RETAIL_AGENT_RO TO USER "swodhin.prajapati";

-- 6. Check it: reading works ...
USE ROLE RETAIL_AGENT_RO;
USE WAREHOUSE RETAIL_WH;
SELECT COUNT(*) FROM RETAIL_DW.GOLD_3.FCT_SALES;                    -- expect 17293
SELECT COUNT(*) FROM RETAIL_DW.SILVER_3.HISTORICAL_SALES_CLEAN;     -- expect about 7.6 million

-- ... and writing doesn't. This must fail with "Insufficient privileges".
CREATE TABLE RETAIL_DW.GOLD_3.SHOULD_NOT_EXIST (ID NUMBER);

-- 7. Go back to your admin role for your own work.
USE ROLE ACCOUNTADMIN;
