------------------------------------------------------------
-- Nested Document Extraction MVP - Test & Validation
-- Run AFTER 01_setup_database.sql and 02_create_stored_procs.sql
--
-- STEP 0: Upload sample_upload/claim_package.zip to the stage
--         via Snowsight (Catalog > Database Explorer >
--         NESTED_DOC_AI > EXTRACTION > NESTED_DOC_STAGE > +Files)
--         Upload to the path: uploads/test_batch/
------------------------------------------------------------

USE DATABASE NESTED_DOC_AI;
USE SCHEMA EXTRACTION;
USE WAREHOUSE NESTED_DOC_WH;

------------------------------------------------------------
-- 1. Verify stage contents after upload
------------------------------------------------------------
ALTER STAGE NESTED_DOC_STAGE REFRESH;

SELECT RELATIVE_PATH, SIZE, LAST_MODIFIED
FROM DIRECTORY(@NESTED_DOC_STAGE)
ORDER BY RELATIVE_PATH;

------------------------------------------------------------
-- 2. Run the unpacking procedure
------------------------------------------------------------
CALL UNPACK_NESTED_DOCUMENTS('test_batch_001', 'uploads/test_batch/');

------------------------------------------------------------
-- 3. Check the file manifest
------------------------------------------------------------
SELECT
    extracted_path,
    file_type,
    nesting_depth,
    parent_file,
    is_leaf,
    status
FROM FILE_MANIFEST
WHERE batch_id = 'test_batch_001'
ORDER BY nesting_depth, extracted_path;

SELECT
    COUNT(*) AS total_files,
    SUM(CASE WHEN is_leaf THEN 1 ELSE 0 END) AS leaf_files,
    SUM(CASE WHEN NOT is_leaf THEN 1 ELSE 0 END) AS container_files,
    MAX(nesting_depth) AS max_depth
FROM FILE_MANIFEST
WHERE batch_id = 'test_batch_001';

------------------------------------------------------------
-- 4. Verify extracted files are on stage
------------------------------------------------------------
SELECT RELATIVE_PATH, SIZE
FROM DIRECTORY(@NESTED_DOC_STAGE)
WHERE RELATIVE_PATH LIKE 'extracted/test_batch_001%'
ORDER BY RELATIVE_PATH;

------------------------------------------------------------
-- 5. Run AI extraction
------------------------------------------------------------
CALL RUN_AI_EXTRACTION('test_batch_001', 'INSURANCE_DOCS');

------------------------------------------------------------
-- 6. View extraction results
------------------------------------------------------------
SELECT
    file_path,
    file_type,
    nesting_depth,
    extracted_data
FROM EXTRACTION_RESULTS
WHERE batch_id = 'test_batch_001'
ORDER BY extraction_timestamp;

------------------------------------------------------------
-- 7. Parse extracted data into columns
------------------------------------------------------------
SELECT
    file_path,
    file_type,
    nesting_depth,
    extracted_data:response:document_type::STRING AS document_type,
    extracted_data:response:policy_number::STRING AS policy_number,
    extracted_data:response:claim_number::STRING AS claim_number,
    extracted_data:response:insured_name::STRING AS insured_name,
    extracted_data:response:coverage_type::STRING AS coverage_type,
    extracted_data:response:premium_amount::STRING AS premium_amount,
    extracted_data:response:claim_amount::STRING AS claim_amount,
    extracted_data:response:carrier_name::STRING AS carrier_name,
    extracted_data:response:effective_date::STRING AS effective_date,
    extracted_data:response:expiration_date::STRING AS expiration_date,
    extracted_data:response:agent_broker::STRING AS agent_broker,
    extracted_data:response:summary::STRING AS summary
FROM EXTRACTION_RESULTS
WHERE batch_id = 'test_batch_001'
ORDER BY extraction_timestamp;

------------------------------------------------------------
-- 8. Sample analytics: Claims summary
------------------------------------------------------------
SELECT
    extracted_data:response:document_type::STRING AS doc_type,
    COUNT(*) AS doc_count
FROM EXTRACTION_RESULTS
WHERE batch_id = 'test_batch_001'
GROUP BY 1
ORDER BY 2 DESC;

SELECT
    extracted_data:response:claim_number::STRING AS claim_number,
    extracted_data:response:coverage_type::STRING AS coverage_type,
    extracted_data:response:claim_amount::STRING AS claim_amount,
    extracted_data:response:carrier_name::STRING AS carrier_name
FROM EXTRACTION_RESULTS
WHERE batch_id = 'test_batch_001'
  AND extracted_data:response:claim_number IS NOT NULL
  AND extracted_data:response:claim_number::STRING != 'None';

------------------------------------------------------------
-- 9. Cleanup (optional)
------------------------------------------------------------
-- DELETE FROM FILE_MANIFEST WHERE batch_id = 'test_batch_001';
-- DELETE FROM EXTRACTION_RESULTS WHERE batch_id = 'test_batch_001';
-- REMOVE @NESTED_DOC_STAGE/uploads/test_batch/;
-- REMOVE @NESTED_DOC_STAGE/extracted/test_batch_001/;
