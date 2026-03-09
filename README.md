# Nested Document Extraction with Snowflake AI

Recursively unpack nested document archives (ZIP > email > ZIP > PDF) and extract structured data using Snowflake's [AI_EXTRACT](https://docs.snowflake.com/en/sql-reference/functions/ai_extract) function. Includes a Streamlit-in-Snowflake app for interactive upload and visualization.

## What It Does

```
claim_package.zip
  ├── original_claim_email.eml
  │     ├── loss_report.pdf          ← AI_EXTRACT
  │     └── photos.zip
  │           ├── damage_photo_1.png ← AI_EXTRACT
  │           └── damage_photo_2.png ← AI_EXTRACT
  ├── policy_documents/
  │     ├── certificate.pdf          ← AI_EXTRACT
  │     └── declaration.pdf          ← AI_EXTRACT
  └── adjuster_email.eml
        └── adjuster_notes.pdf       ← AI_EXTRACT
```

A Python stored procedure recursively unpacks containers (ZIP, EML, MSG), writes leaf documents back to a Snowflake stage, then a SQL stored procedure runs `AI_EXTRACT` on every leaf file with a configurable response schema. Results are stored in a structured table.

## Architecture

| Component | Description |
|-----------|-------------|
| `UNPACK_NESTED_DOCUMENTS` | Python stored proc — recursively unpacks ZIP, EML, MSG using `mail-parser` and `extract-msg` (installed via PyPI artifact repository) |
| `RUN_AI_EXTRACTION` | SQL stored proc — runs `AI_EXTRACT` on all leaf files with a prompt template |
| `PROCESS_BATCH` | Convenience wrapper — calls unpack then extract in sequence |
| `app.py` | Streamlit-in-Snowflake app with upload, extraction overview, document details, and file tree tabs |

## Prerequisites

- Snowflake account with access to [Cortex AI Functions](https://docs.snowflake.com/en/user-guide/snowflake-cortex/aisql) (AI_EXTRACT)
- `ACCOUNTADMIN` role (or a role with `CREATE DATABASE`, `CREATE WAREHOUSE`, `CREATE ROLE` privileges) for initial setup
- The `SNOWFLAKE.CORTEX_USER` database role and `USE AI FUNCTIONS` privilege granted to the role running the stored procedures

## Setup

### Step 1: Create Database Objects

Run the setup script with a role that has sufficient privileges:

```sql
-- Run in Snowsight or SnowSQL
-- Creates: database, schema, warehouse, stage, tables, role, grants
@01_setup_database.sql
```

This creates:
- **Database**: `NESTED_DOC_AI`
- **Schema**: `NESTED_DOC_AI.EXTRACTION`
- **Warehouse**: `NESTED_DOC_WH` (XS — larger does not improve AI_EXTRACT performance)
- **Stage**: `NESTED_DOC_STAGE` (internal, SSE encrypted, directory table enabled)
- **Tables**: `FILE_MANIFEST`, `EXTRACTION_RESULTS`, `PROMPT_TEMPLATES`
- **Role**: `NESTED_DOC_ROLE` with all required grants

After running, grant the role to your user:

```sql
GRANT ROLE NESTED_DOC_ROLE TO USER <YOUR_USERNAME>;
```

### Step 2: Create Stored Procedures

```sql
@02_create_stored_procs.sql
```

This creates the three stored procedures that power the extraction pipeline.

### Step 3: Generate Sample Files (Optional)

Generate synthetic nested test archives locally:

```bash
pip install fpdf2 Pillow
python generate_sample_files.py
```

This produces three sample ZIPs in `sample_upload/` with realistic nested structures (emails with PDF attachments inside ZIPs).

### Step 4: Deploy the Streamlit App

1. In Snowsight, go to **Projects > Streamlit**
2. Click **+ Streamlit App**
3. Select database `NESTED_DOC_AI`, schema `EXTRACTION`, warehouse `NESTED_DOC_WH`
4. Replace the default code with the contents of `app.py`
5. Upload `environment.yml` via the package manager

Or deploy via SQL:

```sql
USE ROLE NESTED_DOC_ROLE;
USE DATABASE NESTED_DOC_AI;
USE SCHEMA EXTRACTION;

-- Upload app files to a stage, then create the Streamlit app
PUT file://app.py @NESTED_DOC_STAGE/streamlit/ AUTO_COMPRESS=FALSE OVERWRITE=TRUE;
PUT file://environment.yml @NESTED_DOC_STAGE/streamlit/ AUTO_COMPRESS=FALSE OVERWRITE=TRUE;
```

### Step 5: Test Without the App (Optional)

You can test the stored procedures directly via SQL. See `03_test_extraction.sql` for step-by-step instructions:

1. Upload a sample ZIP to the stage
2. Call `UNPACK_NESTED_DOCUMENTS` to recursively unpack
3. Query `FILE_MANIFEST` to see the discovered file tree
4. Call `RUN_AI_EXTRACTION` to extract structured data
5. Query `EXTRACTION_RESULTS` for the output

## File Overview

| File | Description |
|------|-------------|
| `01_setup_database.sql` | Database, schema, warehouse, stage, tables, role, and grants |
| `02_create_stored_procs.sql` | Python + SQL stored procedures for unpacking and extraction |
| `03_test_extraction.sql` | Manual test and validation queries |
| `app.py` | Streamlit-in-Snowflake app (4 tabs: Upload, Overview, Details, File Tree) |
| `environment.yml` | Streamlit app dependencies |
| `generate_sample_files.py` | Generates synthetic nested test archives |

## Customizing the Extraction Schema

The extraction schema is defined in the `PROMPT_TEMPLATES` table. The default `INSURANCE_DOCS` template extracts insurance-specific fields. To create your own:

```sql
INSERT INTO NESTED_DOC_AI.EXTRACTION.PROMPT_TEMPLATES
SELECT
  'MY_TEMPLATE',
  'Description of what to extract',
  PARSE_JSON('{
    "schema": {
      "type": "object",
      "properties": {
        "field_name": {
          "description": "What this field represents",
          "type": "string"
        }
      }
    }
  }');
```

The template will appear in the Streamlit app's dropdown automatically.

## Supported File Types

**Containers** (recursively unpacked):
- `.zip`, `.gz`, `.tar.gz` — archive formats
- `.eml` — email files (attachments extracted via `mail-parser`)
- `.msg` — Outlook email files (attachments extracted via `extract-msg`)

**Leaf documents** (processed by AI_EXTRACT):
- `.pdf`, `.docx`, `.doc`, `.pptx`, `.ppt`
- `.png`, `.jpg`, `.jpeg`, `.tif`, `.tiff`, `.bmp`, `.gif`, `.webp`
- `.htm`, `.html`, `.txt`, `.md`, `.eml`

## Cost Notes

- **AI_EXTRACT** is billed per token (~970 tokens per document page). See the [Snowflake Service Consumption Table](https://www.snowflake.com/legal-files/CreditConsumptionTable.pdf).
- Use an **XS warehouse** — larger warehouses do not improve AI_EXTRACT throughput.
- The unpacking stored procedure uses standard warehouse compute (minimal cost).
