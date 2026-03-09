------------------------------------------------------------
-- Nested Document Extraction MVP - Stored Procedures
-- Run AFTER 01_setup_database.sql
------------------------------------------------------------

USE DATABASE NESTED_DOC_AI;
USE SCHEMA EXTRACTION;
USE WAREHOUSE NESTED_DOC_WH;

------------------------------------------------------------
-- 1. UNPACK_NESTED_DOCUMENTS
--    Recursively unpacks ZIP, EML, MSG files from stage,
--    writes leaf documents back to stage, and populates
--    the FILE_MANIFEST table.
------------------------------------------------------------
CREATE OR REPLACE PROCEDURE UNPACK_NESTED_DOCUMENTS(
    BATCH_ID VARCHAR,
    STAGE_PREFIX VARCHAR
)
RETURNS VARCHAR
LANGUAGE PYTHON
RUNTIME_VERSION = '3.11'
ARTIFACT_REPOSITORY = snowflake.snowpark.pypi_shared_repository
PACKAGES = ('snowflake-snowpark-python', 'mail-parser', 'extract-msg')
HANDLER = 'run'
EXECUTE AS CALLER
AS
$$
import zipfile
import tarfile
import gzip
import io
import os
import base64
import tempfile
import json

LEAF_EXTENSIONS = {
    '.pdf', '.docx', '.doc', '.pptx', '.ppt',
    '.png', '.jpg', '.jpeg', '.tif', '.tiff',
    '.bmp', '.gif', '.webp',
    '.htm', '.html', '.txt', '.md'
}

CONTAINER_EXTENSIONS = {'.zip', '.gz', '.tar', '.eml', '.msg'}

def get_file_extension(filename):
    name_lower = filename.lower()
    if name_lower.endswith('.tar.gz'):
        return '.tar.gz'
    return os.path.splitext(name_lower)[1]

def is_leaf(filename):
    ext = get_file_extension(filename)
    return ext in LEAF_EXTENSIONS

def is_container(filename):
    ext = get_file_extension(filename)
    return ext in CONTAINER_EXTENSIONS

def unpack_zip(data_bytes):
    extracted = {}
    try:
        with zipfile.ZipFile(io.BytesIO(data_bytes)) as zf:
            for name in zf.namelist():
                if name.endswith('/'):
                    continue
                extracted[name] = zf.read(name)
    except zipfile.BadZipFile:
        pass
    return extracted

def unpack_targz(data_bytes):
    extracted = {}
    try:
        with tarfile.open(fileobj=io.BytesIO(data_bytes), mode='r:gz') as tf:
            for member in tf.getmembers():
                if member.isfile():
                    f = tf.extractfile(member)
                    if f:
                        extracted[member.name] = f.read()
    except Exception:
        pass
    return extracted

def unpack_gz(data_bytes, original_name):
    extracted = {}
    try:
        decompressed = gzip.decompress(data_bytes)
        inner_name = original_name.replace('.gz', '') if original_name.endswith('.gz') else 'decompressed_file'
        extracted[inner_name] = decompressed
    except Exception:
        pass
    return extracted

def unpack_eml(data_bytes):
    import mailparser
    extracted = {}
    metadata = {}
    try:
        mail = mailparser.parse_from_bytes(data_bytes)
        metadata = {
            'subject': mail.subject or '',
            'from': mail.from_ or '',
            'to': mail.to or [],
            'date': str(mail.date) if mail.date else '',
            'body_plain': (mail.text_plain[0] if mail.text_plain else ''),
        }
        for att in mail.attachments:
            filename = att.get('filename', 'unknown_attachment')
            payload = att.get('payload', '')
            if att.get('binary', False):
                try:
                    file_bytes = base64.b64decode(payload)
                except Exception:
                    file_bytes = payload.encode('utf-8') if isinstance(payload, str) else payload
            else:
                file_bytes = payload.encode('utf-8') if isinstance(payload, str) else payload
            extracted[filename] = file_bytes
    except Exception as e:
        metadata['parse_error'] = str(e)
    return extracted, metadata

def unpack_msg(data_bytes):
    import extract_msg
    extracted = {}
    metadata = {}
    tmp_path = None
    try:
        tmp_path = tempfile.mktemp(suffix='.msg')
        with open(tmp_path, 'wb') as f:
            f.write(data_bytes)
        msg = extract_msg.openMsg(tmp_path)
        metadata = {
            'subject': msg.subject or '',
            'from': msg.sender or '',
            'to': msg.to or '',
            'date': str(msg.date) if msg.date else '',
            'body_plain': msg.body or '',
        }
        for att in msg.attachments:
            try:
                filename = att.longFilename or att.shortFilename or 'unknown_attachment'
                att_data = att.data
                if att_data:
                    extracted[filename] = att_data
            except Exception:
                continue
        msg.close()
    except Exception as e:
        metadata['parse_error'] = str(e)
    finally:
        if tmp_path and os.path.exists(tmp_path):
            os.remove(tmp_path)
    return extracted, metadata

def write_file_to_stage(session, stage_name, stage_path, file_bytes):
    tmp_dir = tempfile.mkdtemp()
    filename = os.path.basename(stage_path)
    local_path = os.path.join(tmp_dir, filename)
    with open(local_path, 'wb') as f:
        f.write(file_bytes)
    stage_dir = os.path.dirname(stage_path)
    target = f"@{stage_name}/{stage_dir}" if stage_dir else f"@{stage_name}"
    session.file.put(
        local_path,
        target,
        auto_compress=False,
        overwrite=True
    )
    os.remove(local_path)
    os.rmdir(tmp_dir)

def read_file_from_stage(session, stage_name, file_path):
    from snowflake.snowpark.files import SnowflakeFile
    stage_url = f"@{stage_name}/{file_path}"
    try:
        scoped_url_result = session.sql(
            f"SELECT BUILD_SCOPED_FILE_URL('{stage_url}', '{file_path}')"
        ).collect()
    except Exception:
        pass
    tmp_dir = tempfile.mkdtemp()
    local_filename = os.path.basename(file_path)
    local_path = os.path.join(tmp_dir, local_filename)
    try:
        session.file.get(stage_url, tmp_dir)
        actual_path = local_path
        if not os.path.exists(actual_path):
            files_in_dir = os.listdir(tmp_dir)
            if files_in_dir:
                actual_path = os.path.join(tmp_dir, files_in_dir[0])
        with open(actual_path, 'rb') as f:
            data = f.read()
        return data
    except Exception as e:
        raise Exception(f"Failed to read {stage_url}: {str(e)}")
    finally:
        for fname in os.listdir(tmp_dir):
            os.remove(os.path.join(tmp_dir, fname))
        os.rmdir(tmp_dir)

def insert_manifest_row(session, batch_id, original_file, extracted_path,
                        file_type, nesting_depth, parent_file, is_leaf_flag, status='PENDING'):
    session.sql(f"""
        INSERT INTO FILE_MANIFEST
            (batch_id, original_file, extracted_path, file_type, nesting_depth, parent_file, is_leaf, status)
        VALUES
            ('{batch_id}', '{original_file}', '{extracted_path}',
             '{file_type}', {nesting_depth}, '{parent_file}', {is_leaf_flag}, '{status}')
    """).collect()

def run(session, batch_id, stage_prefix):
    stage_name = "NESTED_DOC_AI.EXTRACTION.NESTED_DOC_STAGE"
    extract_base = f"extracted/{batch_id}"

    files_result = session.sql(f"""
        SELECT RELATIVE_PATH, SIZE
        FROM DIRECTORY(@{stage_name})
        WHERE RELATIVE_PATH LIKE '{stage_prefix}%'
          AND RELATIVE_PATH NOT LIKE 'extracted/%'
    """).collect()

    if not files_result:
        return json.dumps({"status": "error", "message": "No files found in stage prefix"})

    queue = []
    for row in files_result:
        rel_path = row['RELATIVE_PATH']
        queue.append({
            'stage_path': rel_path,
            'original_file': rel_path,
            'parent_file': 'ROOT',
            'nesting_depth': 0
        })

    total_leaves = 0
    total_containers = 0
    max_depth = 0
    processed = set()

    while queue:
        item = queue.pop(0)
        stage_path = item['stage_path']
        original_file = item['original_file']
        parent_file = item['parent_file']
        depth = item['nesting_depth']
        max_depth = max(max_depth, depth)

        if stage_path in processed:
            continue
        processed.add(stage_path)

        filename = os.path.basename(stage_path)
        ext = get_file_extension(filename)

        if is_leaf(filename):
            insert_manifest_row(
                session, batch_id, original_file, stage_path,
                ext, depth, parent_file, True
            )
            total_leaves += 1
            continue

        if not is_container(filename):
            insert_manifest_row(
                session, batch_id, original_file, stage_path,
                ext, depth, parent_file, False, 'SKIPPED'
            )
            continue

        total_containers += 1

        try:
            file_data = read_file_from_stage(session, stage_name, stage_path)
        except Exception as e:
            insert_manifest_row(
                session, batch_id, original_file, stage_path,
                ext, depth, parent_file, False, f'READ_ERROR: {str(e)[:100]}'
            )
            continue

        extracted_files = {}
        email_metadata = {}

        if ext == '.zip':
            extracted_files = unpack_zip(file_data)
        elif ext == '.tar.gz':
            extracted_files = unpack_targz(file_data)
        elif ext == '.gz':
            extracted_files = unpack_gz(file_data, filename)
        elif ext == '.eml':
            extracted_files, email_metadata = unpack_eml(file_data)
            if email_metadata.get('body_plain'):
                body_filename = filename.replace('.eml', '_body.txt')
                body_path = f"{extract_base}/{body_filename}"
                write_file_to_stage(session, stage_name, body_path, 
                                   email_metadata['body_plain'].encode('utf-8'))
                insert_manifest_row(
                    session, batch_id, original_file, body_path,
                    '.txt', depth + 1, stage_path, True
                )
                total_leaves += 1
        elif ext == '.msg':
            extracted_files, email_metadata = unpack_msg(file_data)
            if email_metadata.get('body_plain'):
                body_filename = filename.replace('.msg', '_body.txt')
                body_path = f"{extract_base}/{body_filename}"
                write_file_to_stage(session, stage_name, body_path,
                                   email_metadata['body_plain'].encode('utf-8'))
                insert_manifest_row(
                    session, batch_id, original_file, body_path,
                    '.txt', depth + 1, stage_path, True
                )
                total_leaves += 1

        insert_manifest_row(
            session, batch_id, original_file, stage_path,
            ext, depth, parent_file, False, 'UNPACKED'
        )

        for child_name, child_data in extracted_files.items():
            safe_name = child_name.replace('\\', '/').lstrip('/')
            child_stage_path = f"{extract_base}/{safe_name}"

            write_file_to_stage(session, stage_name, child_stage_path, child_data)

            queue.append({
                'stage_path': child_stage_path,
                'original_file': original_file,
                'parent_file': stage_path,
                'nesting_depth': depth + 1
            })

    session.sql(f"ALTER STAGE {stage_name} REFRESH").collect()

    return json.dumps({
        "status": "success",
        "batch_id": batch_id,
        "total_leaves": total_leaves,
        "total_containers": total_containers,
        "max_nesting_depth": max_depth,
        "total_files_processed": len(processed)
    })
$$;


------------------------------------------------------------
-- 2. RUN_AI_EXTRACTION
--    Runs AI_EXTRACT on all leaf files in a batch
--    and inserts results into EXTRACTION_RESULTS.
------------------------------------------------------------
CREATE OR REPLACE PROCEDURE RUN_AI_EXTRACTION(
    BATCH_ID VARCHAR,
    TEMPLATE_ID VARCHAR
)
RETURNS VARCHAR
LANGUAGE SQL
EXECUTE AS CALLER
AS
$$
DECLARE
    stage_name VARCHAR DEFAULT 'NESTED_DOC_AI.EXTRACTION.NESTED_DOC_STAGE';
    response_fmt VARIANT;
    leaf_count INTEGER;
    success_count INTEGER DEFAULT 0;
    error_count INTEGER DEFAULT 0;
BEGIN
    SELECT response_format INTO :response_fmt
    FROM PROMPT_TEMPLATES
    WHERE template_id = :TEMPLATE_ID;

    IF (response_fmt IS NULL) THEN
        RETURN '{"status": "error", "message": "Template not found: ' || :TEMPLATE_ID || '"}';
    END IF;

    SELECT COUNT(*) INTO :leaf_count
    FROM FILE_MANIFEST
    WHERE batch_id = :BATCH_ID AND is_leaf = TRUE AND status = 'PENDING';

    IF (leaf_count = 0) THEN
        RETURN '{"status": "error", "message": "No pending leaf files found for batch"}';
    END IF;

    INSERT INTO EXTRACTION_RESULTS (batch_id, source_archive, file_path, file_type, nesting_depth, parent_file, extracted_data)
    SELECT
        m.batch_id,
        m.original_file,
        m.extracted_path,
        m.file_type,
        m.nesting_depth,
        m.parent_file,
        AI_EXTRACT(
            file => TO_FILE('@' || :stage_name, m.extracted_path),
            responseFormat => :response_fmt
        )
    FROM FILE_MANIFEST m
    WHERE m.batch_id = :BATCH_ID
      AND m.is_leaf = TRUE
      AND m.status = 'PENDING'
      AND m.file_type IN ('.pdf', '.docx', '.doc', '.pptx', '.ppt',
                          '.png', '.jpg', '.jpeg', '.tif', '.tiff',
                          '.bmp', '.gif', '.webp',
                          '.htm', '.html', '.txt', '.md', '.eml');

    UPDATE FILE_MANIFEST
    SET status = 'EXTRACTED'
    WHERE batch_id = :BATCH_ID AND is_leaf = TRUE AND status = 'PENDING';

    SELECT COUNT(*) INTO :success_count
    FROM EXTRACTION_RESULTS
    WHERE batch_id = :BATCH_ID;

    RETURN '{"status": "success", "batch_id": "' || :BATCH_ID || '", "files_extracted": ' || :success_count::VARCHAR || '}';
END;
$$;


------------------------------------------------------------
-- 3. PROCESS_BATCH (convenience wrapper)
--    Calls unpack then extract in sequence.
------------------------------------------------------------
CREATE OR REPLACE PROCEDURE PROCESS_BATCH(
    BATCH_ID VARCHAR,
    STAGE_PREFIX VARCHAR,
    TEMPLATE_ID VARCHAR
)
RETURNS VARCHAR
LANGUAGE SQL
EXECUTE AS CALLER
AS
$$
DECLARE
    unpack_result VARCHAR;
    extract_result VARCHAR;
BEGIN
    CALL UNPACK_NESTED_DOCUMENTS(:BATCH_ID, :STAGE_PREFIX);
    unpack_result := (SELECT * FROM TABLE(RESULT_SCAN(LAST_QUERY_ID())));

    CALL RUN_AI_EXTRACTION(:BATCH_ID, :TEMPLATE_ID);
    extract_result := (SELECT * FROM TABLE(RESULT_SCAN(LAST_QUERY_ID())));

    RETURN '{"unpack": ' || :unpack_result || ', "extract": ' || :extract_result || '}';
END;
$$;
