------------------------------------------------------------
-- Nested Document Extraction MVP - Database Setup
-- Run this script with ACCOUNTADMIN or a role that has
-- CREATE DATABASE, CREATE ROLE privileges.
------------------------------------------------------------

USE ROLE ACCOUNTADMIN;

------------------------------------------------------------
-- 1. Database & Schema
------------------------------------------------------------
CREATE DATABASE IF NOT EXISTS NESTED_DOC_AI;
CREATE SCHEMA IF NOT EXISTS NESTED_DOC_AI.EXTRACTION;

USE DATABASE NESTED_DOC_AI;
USE SCHEMA EXTRACTION;

------------------------------------------------------------
-- 2. Warehouse (XS recommended for AI_EXTRACT)
------------------------------------------------------------
CREATE WAREHOUSE IF NOT EXISTS NESTED_DOC_WH
  WAREHOUSE_SIZE = 'XSMALL'
  AUTO_SUSPEND = 120
  AUTO_RESUME = TRUE;

------------------------------------------------------------
-- 3. Internal Stage with Directory Table
------------------------------------------------------------
CREATE STAGE IF NOT EXISTS NESTED_DOC_STAGE
  DIRECTORY = (ENABLE = TRUE)
  ENCRYPTION = (TYPE = 'SNOWFLAKE_SSE');

------------------------------------------------------------
-- 4. Tables
------------------------------------------------------------

CREATE OR REPLACE TABLE FILE_MANIFEST (
  batch_id          VARCHAR,
  original_file     VARCHAR,
  extracted_path    VARCHAR,
  file_type         VARCHAR,
  nesting_depth     NUMBER,
  parent_file       VARCHAR,
  is_leaf           BOOLEAN,
  status            VARCHAR DEFAULT 'PENDING',
  created_at        TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP()
);

CREATE OR REPLACE TABLE EXTRACTION_RESULTS (
  extraction_id         NUMBER AUTOINCREMENT,
  batch_id              VARCHAR,
  source_archive        VARCHAR,
  file_path             VARCHAR,
  file_type             VARCHAR,
  nesting_depth         NUMBER,
  parent_file           VARCHAR,
  extracted_data        VARIANT,
  extraction_timestamp  TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP()
);

CREATE OR REPLACE TABLE PROMPT_TEMPLATES (
  template_id     VARCHAR PRIMARY KEY,
  description     VARCHAR,
  response_format VARIANT
);

------------------------------------------------------------
-- 5. Insurance-Specific Prompt Template
------------------------------------------------------------
INSERT INTO PROMPT_TEMPLATES
SELECT
  'INSURANCE_DOCS',
  'Extract insurance-related fields from documents',
  PARSE_JSON('{
    "schema": {
      "type": "object",
      "properties": {
        "document_type": {
          "description": "Type of document (e.g., policy, claim, invoice, correspondence, certificate of insurance, loss report)",
          "type": "string"
        },
        "policy_number": {
          "description": "Insurance policy number",
          "type": "string"
        },
        "claim_number": {
          "description": "Claim or reference number",
          "type": "string"
        },
        "insured_name": {
          "description": "Name of the insured party or policyholder",
          "type": "string"
        },
        "insured_address": {
          "description": "Address of the insured party",
          "type": "string"
        },
        "effective_date": {
          "description": "Policy effective date or document date",
          "type": "string"
        },
        "expiration_date": {
          "description": "Policy expiration date",
          "type": "string"
        },
        "coverage_type": {
          "description": "Type of coverage (e.g., general liability, property, auto, workers comp, umbrella)",
          "type": "string"
        },
        "premium_amount": {
          "description": "Premium or amount due",
          "type": "string"
        },
        "claim_amount": {
          "description": "Claim amount or loss amount",
          "type": "string"
        },
        "carrier_name": {
          "description": "Insurance carrier or company name",
          "type": "string"
        },
        "agent_broker": {
          "description": "Agent or broker name",
          "type": "string"
        },
        "summary": {
          "description": "Brief summary of the document contents in 1-2 sentences",
          "type": "string"
        }
      }
    }
  }');

------------------------------------------------------------
-- 6. Custom Role & Grants
------------------------------------------------------------
CREATE ROLE IF NOT EXISTS NESTED_DOC_ROLE;

GRANT DATABASE ROLE SNOWFLAKE.CORTEX_USER TO ROLE NESTED_DOC_ROLE;

GRANT USAGE ON DATABASE NESTED_DOC_AI TO ROLE NESTED_DOC_ROLE;
GRANT USAGE ON SCHEMA NESTED_DOC_AI.EXTRACTION TO ROLE NESTED_DOC_ROLE;

GRANT USAGE, OPERATE ON WAREHOUSE NESTED_DOC_WH TO ROLE NESTED_DOC_ROLE;

GRANT ALL ON STAGE NESTED_DOC_AI.EXTRACTION.NESTED_DOC_STAGE TO ROLE NESTED_DOC_ROLE;
GRANT ALL ON TABLE NESTED_DOC_AI.EXTRACTION.FILE_MANIFEST TO ROLE NESTED_DOC_ROLE;
GRANT ALL ON TABLE NESTED_DOC_AI.EXTRACTION.EXTRACTION_RESULTS TO ROLE NESTED_DOC_ROLE;
GRANT ALL ON TABLE NESTED_DOC_AI.EXTRACTION.PROMPT_TEMPLATES TO ROLE NESTED_DOC_ROLE;

GRANT CREATE FUNCTION ON SCHEMA NESTED_DOC_AI.EXTRACTION TO ROLE NESTED_DOC_ROLE;
GRANT CREATE PROCEDURE ON SCHEMA NESTED_DOC_AI.EXTRACTION TO ROLE NESTED_DOC_ROLE;
GRANT CREATE TABLE ON SCHEMA NESTED_DOC_AI.EXTRACTION TO ROLE NESTED_DOC_ROLE;
GRANT CREATE STREAM ON SCHEMA NESTED_DOC_AI.EXTRACTION TO ROLE NESTED_DOC_ROLE;
GRANT CREATE TASK ON SCHEMA NESTED_DOC_AI.EXTRACTION TO ROLE NESTED_DOC_ROLE;
GRANT CREATE STREAMLIT ON SCHEMA NESTED_DOC_AI.EXTRACTION TO ROLE NESTED_DOC_ROLE;
GRANT EXECUTE TASK ON ACCOUNT TO ROLE NESTED_DOC_ROLE;

GRANT DATABASE ROLE SNOWFLAKE.PYPI_REPOSITORY_USER TO ROLE NESTED_DOC_ROLE;

-- Grant role to your user (update with actual username)
-- GRANT ROLE NESTED_DOC_ROLE TO USER <YOUR_USERNAME>;

------------------------------------------------------------
-- 7. Set context for subsequent scripts
------------------------------------------------------------
USE ROLE NESTED_DOC_ROLE;
USE WAREHOUSE NESTED_DOC_WH;
USE DATABASE NESTED_DOC_AI;
USE SCHEMA EXTRACTION;
