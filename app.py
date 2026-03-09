import streamlit as st
import json
import uuid
import tempfile
import os
import pandas as pd

try:
    from snowflake.snowpark.context import get_active_session
    session = get_active_session()
except Exception:
    from snowflake.snowpark import Session
    session = Session.builder.config("connection_name", "default").create()

STAGE = "NESTED_DOC_AI.EXTRACTION.NESTED_DOC_STAGE"

TREE_ICONS = {
    ".zip": ":material/folder_zip:",
    ".eml": ":material/mail:",
    ".msg": ":material/mail:",
    ".pdf": ":material/picture_as_pdf:",
    ".png": ":material/image:",
    ".jpg": ":material/image:",
    ".jpeg": ":material/image:",
    ".txt": ":material/article:",
    ".docx": ":material/description:",
    ".doc": ":material/description:",
    ".pptx": ":material/slideshow:",
    ".html": ":material/code:",
    ".htm": ":material/code:",
}

def icon_for(ft):
    return TREE_ICONS.get(ft, ":material/draft:")

def parse_extracted(data):
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except Exception:
            return {}
    return data if isinstance(data, dict) else {}

def short_name(path):
    return path.split("/")[-1] if "/" in path else path

DISPLAY_LABELS = {
    "document_type": "Document Type",
    "policy_number": "Policy #",
    "claim_number": "Claim #",
    "insured_name": "Insured",
    "insured_address": "Address",
    "effective_date": "Effective",
    "expiration_date": "Expiration",
    "coverage_type": "Coverage",
    "premium_amount": "Premium",
    "claim_amount": "Claim Amount",
    "carrier_name": "Carrier",
    "agent_broker": "Agent/Broker",
    "summary": "Summary",
}


st.title(":material/layers: Nested Document Extraction")
st.caption("Recursively unpack nested archives and extract structured insurance data with Snowflake AI")

tab_upload, tab_overview, tab_details, tab_manifest = st.tabs([
    ":material/upload_file: Upload & Process",
    ":material/dashboard: Extraction Overview",
    ":material/table_chart: Document Details",
    ":material/account_tree: File Tree & Manifest",
])


with tab_upload:
    uploaded_files = st.file_uploader(
        "Drop your nested document archive here",
        type=["zip", "eml", "msg", "pdf", "docx", "doc", "pptx", "png", "jpg", "jpeg", "tif", "tiff", "txt", "html"],
        accept_multiple_files=True,
    )

    templates_df = session.sql(
        "SELECT template_id, description FROM NESTED_DOC_AI.EXTRACTION.PROMPT_TEMPLATES"
    ).to_pandas()
    template_options = dict(zip(templates_df["TEMPLATE_ID"], templates_df["DESCRIPTION"]))

    selected_template = st.selectbox(
        "Extraction template",
        options=list(template_options.keys()),
        format_func=lambda x: f"{x} -- {template_options.get(x, '')}",
    )

    if uploaded_files:
        for uf in uploaded_files:
            st.caption(f":material/description: `{uf.name}` ({uf.size:,} bytes)")

    col1, col2 = st.columns(2)
    process_btn = col1.button("Process documents", type="primary", disabled=not uploaded_files)
    clear_btn = col2.button("Clear previous results")

    if clear_btn and "batch_id" in st.session_state:
        bid = st.session_state["batch_id"]
        session.sql(f"DELETE FROM NESTED_DOC_AI.EXTRACTION.FILE_MANIFEST WHERE batch_id = '{bid}'").collect()
        session.sql(f"DELETE FROM NESTED_DOC_AI.EXTRACTION.EXTRACTION_RESULTS WHERE batch_id = '{bid}'").collect()
        del st.session_state["batch_id"]
        st.success("Cleared")
        st.rerun()

    if process_btn and uploaded_files:
        batch_id = f"batch_{uuid.uuid4().hex[:12]}"
        st.session_state["batch_id"] = batch_id
        upload_prefix = f"uploads/{batch_id}"

        with st.status("Processing...", expanded=True) as status:
            st.write(":material/cloud_upload: Uploading to Snowflake stage...")
            for uf in uploaded_files:
                tmp_dir = tempfile.mkdtemp()
                tmp_path = os.path.join(tmp_dir, uf.name)
                with open(tmp_path, "wb") as f:
                    f.write(uf.getvalue())
                session.file.put(tmp_path, f"@{STAGE}/{upload_prefix}", auto_compress=False, overwrite=True)
                os.remove(tmp_path)
                os.rmdir(tmp_dir)

            session.sql(f"ALTER STAGE {STAGE} REFRESH").collect()
            st.write(":material/check: Upload complete")

            st.write(":material/folder_open: Recursively unpacking nested documents...")
            unpack_result = session.sql(
                f"CALL NESTED_DOC_AI.EXTRACTION.UNPACK_NESTED_DOCUMENTS('{batch_id}', '{upload_prefix}')"
            ).collect()
            unpack_json = json.loads(unpack_result[0][0])
            leaves = unpack_json.get("total_leaves", 0)
            depth = unpack_json.get("max_nesting_depth", 0)
            st.write(f":material/check: Found **{leaves}** documents across **{depth}** nesting levels")

            if leaves > 0:
                st.write(f":material/psychology: Running AI extraction...")
                extract_result = session.sql(
                    f"CALL NESTED_DOC_AI.EXTRACTION.RUN_AI_EXTRACTION('{batch_id}', '{selected_template}')"
                ).collect()
                extract_json = json.loads(extract_result[0][0])
                st.write(f":material/check: Extracted data from **{extract_json.get('files_extracted', 0)}** documents")

            status.update(label="Processing complete", state="complete", expanded=False)

        st.success("Done! Check the **Extraction Overview** tab to see results.")


with tab_overview:
    bid = st.session_state.get("batch_id")
    if not bid:
        st.info("Upload and process documents in the Upload tab to see results here.")
    else:
        manifest_df = session.sql(f"""
            SELECT extracted_path, file_type, nesting_depth, parent_file, is_leaf, status
            FROM NESTED_DOC_AI.EXTRACTION.FILE_MANIFEST
            WHERE batch_id = '{bid}'
            ORDER BY nesting_depth, extracted_path
        """).to_pandas()

        results_df = session.sql(f"""
            SELECT file_path, file_type, nesting_depth, extracted_data
            FROM NESTED_DOC_AI.EXTRACTION.EXTRACTION_RESULTS
            WHERE batch_id = '{bid}'
            ORDER BY extraction_timestamp
        """).to_pandas()

        if manifest_df.empty:
            st.info("No data yet.")
        else:
            total_files = len(manifest_df)
            leaf_count = int(manifest_df["IS_LEAF"].sum())
            container_count = total_files - leaf_count
            max_depth = int(manifest_df["NESTING_DEPTH"].max())
            extracted_count = len(results_df)
            success_pct = (extracted_count / leaf_count * 100) if leaf_count > 0 else 0

            m1, m2, m3, m4 = st.columns(4)
            m1.metric("Containers unpacked", container_count)
            m2.metric("Documents found", leaf_count)
            m3.metric("Nesting depth", max_depth)
            m4.metric("Extraction success", f"{success_pct:.0f}%",
                       help=f"{extracted_count} of {leaf_count} documents successfully processed by AI_EXTRACT")

            st.divider()

            if not results_df.empty:
                st.subheader("What was extracted")
                st.caption("AI_EXTRACT read every document and pulled structured insurance fields automatically")

                flat_rows = []
                for _, row in results_df.iterrows():
                    data = parse_extracted(row["EXTRACTED_DATA"])
                    flat_row = {"Document": short_name(row["FILE_PATH"]), "Type": row["FILE_TYPE"]}
                    for field_key, label in DISPLAY_LABELS.items():
                        val = data.get(field_key, "")
                        if val and str(val) not in ("None", "null", "N/A", ""):
                            flat_row[label] = str(val)
                        else:
                            flat_row[label] = ""
                    flat_rows.append(flat_row)

                summary_df = pd.DataFrame(flat_rows)
                key_cols = ["Document", "Document Type", "Policy #", "Claim #",
                            "Insured", "Coverage", "Claim Amount", "Carrier"]
                show_cols = [c for c in key_cols if c in summary_df.columns]
                st.dataframe(summary_df[show_cols], hide_index=True,
                             column_config={"Document": st.column_config.TextColumn(width="medium")})

                st.divider()

                st.subheader("What you can do with this data")

                col_a, col_b = st.columns(2)

                with col_a:
                    with st.container(border=True):
                        st.write(":material/search: **Search across all claims**")
                        st.caption("Find any policy, claim, or insured across thousands of nested documents instantly")

                    with st.container(border=True):
                        st.write(":material/analytics: **Claims analytics**")
                        st.caption("Aggregate claim amounts by coverage type, carrier, time period -- no manual data entry")

                with col_b:
                    with st.container(border=True):
                        st.write(":material/fact_check: **Compliance & audit**")
                        st.caption("Verify coverage limits, check for policy gaps, flag missing documents automatically")

                    with st.container(border=True):
                        st.write(":material/sync: **Automate the pipeline**")
                        st.caption("Connect SharePoint via Openflow, add Streams + Tasks -- new files processed automatically")

                unique_policies = set()
                unique_carriers = set()
                coverage_types = {}
                total_claim_amt = 0.0
                for _, row in results_df.iterrows():
                    data = parse_extracted(row["EXTRACTED_DATA"])
                    pol = data.get("policy_number", "")
                    if pol and pol not in ("None", "null", ""):
                        unique_policies.add(pol)
                    car = data.get("carrier_name", "")
                    if car and car not in ("None", "null", ""):
                        unique_carriers.add(car)
                    cov = data.get("coverage_type", "")
                    if cov and cov not in ("None", "null", ""):
                        coverage_types[cov] = coverage_types.get(cov, 0) + 1
                    amt_str = data.get("claim_amount", "")
                    if amt_str and amt_str not in ("None", "null", ""):
                        try:
                            total_claim_amt += float(amt_str.replace("$", "").replace(",", ""))
                        except ValueError:
                            pass

                if unique_policies or unique_carriers or coverage_types:
                    st.divider()
                    st.subheader("Quick analytics from this batch")

                    qa1, qa2, qa3 = st.columns(3)
                    if unique_policies:
                        qa1.metric("Unique policies", len(unique_policies))
                    if unique_carriers:
                        qa2.metric("Carriers", len(unique_carriers))
                    if total_claim_amt > 0:
                        qa3.metric("Total claim value", f"${total_claim_amt:,.2f}")

                    if coverage_types:
                        cov_df = pd.DataFrame([
                            {"Coverage type": k, "Documents": v}
                            for k, v in sorted(coverage_types.items(), key=lambda x: -x[1])
                        ])
                        st.bar_chart(cov_df, x="Coverage type", y="Documents")


with tab_details:
    bid = st.session_state.get("batch_id")
    if not bid:
        st.info("Upload and process documents first.")
    else:
        results_df = session.sql(f"""
            SELECT file_path, file_type, nesting_depth, parent_file, extracted_data, extraction_timestamp
            FROM NESTED_DOC_AI.EXTRACTION.EXTRACTION_RESULTS
            WHERE batch_id = '{bid}'
            ORDER BY extraction_timestamp
        """).to_pandas()

        if results_df.empty:
            st.info("No extraction results yet.")
        else:
            full_rows = []
            for _, row in results_df.iterrows():
                data = parse_extracted(row["EXTRACTED_DATA"])
                flat_row = {
                    "Document": short_name(row["FILE_PATH"]),
                    "Type": row["FILE_TYPE"],
                    "Depth": row["NESTING_DEPTH"],
                }
                for field_key, label in DISPLAY_LABELS.items():
                    val = data.get(field_key, "")
                    flat_row[label] = str(val) if val and str(val) not in ("None", "null") else ""
                full_rows.append(flat_row)

            full_df = pd.DataFrame(full_rows)
            st.dataframe(full_df, hide_index=True,
                         column_config={"Document": st.column_config.TextColumn(width="medium")})

            st.divider()
            for _, row in results_df.iterrows():
                fname = short_name(row["FILE_PATH"])
                data = parse_extracted(row["EXTRACTED_DATA"])
                with st.expander(f"{icon_for(row['FILE_TYPE'])} {fname}"):
                    if isinstance(data, dict):
                        for key, value in data.items():
                            if value and str(value) not in ("None", "null", ""):
                                label = DISPLAY_LABELS.get(key, key.replace("_", " ").title())
                                st.write(f"**{label}:** {value}")
                    else:
                        st.json(row["EXTRACTED_DATA"])


with tab_manifest:
    bid = st.session_state.get("batch_id")
    if not bid:
        st.info("Upload and process documents first.")
    else:
        manifest_df = session.sql(f"""
            SELECT extracted_path, file_type, nesting_depth, parent_file, is_leaf, status
            FROM NESTED_DOC_AI.EXTRACTION.FILE_MANIFEST
            WHERE batch_id = '{bid}'
            ORDER BY nesting_depth, extracted_path
        """).to_pandas()

        if manifest_df.empty:
            st.info("No manifest data.")
        else:
            leaf_count = int(manifest_df["IS_LEAF"].sum())
            max_depth = int(manifest_df["NESTING_DEPTH"].max())

            col_a, col_b, col_c = st.columns(3)
            col_a.metric("Total files", len(manifest_df))
            col_b.metric("Leaf documents", leaf_count)
            col_c.metric("Max depth", max_depth)

            st.subheader("Discovered file tree")
            for _, row in manifest_df.iterrows():
                depth = int(row["NESTING_DEPTH"])
                fname = short_name(row["EXTRACTED_PATH"])
                icon = icon_for(row["FILE_TYPE"])
                prefix = "│   " * max(0, depth - 1) + ("├── " if depth > 0 else "")
                leaf_tag = "  :green-badge[extractable]" if row["IS_LEAF"] else ""
                st.caption(f"`{prefix}`{icon} **{fname}**{leaf_tag}")

            st.divider()
            show_filter = st.segmented_control(
                "Filter", options=["All", "Extractable only", "Containers only"], default="All"
            )
            filtered = manifest_df
            if show_filter == "Extractable only":
                filtered = manifest_df[manifest_df["IS_LEAF"] == True]
            elif show_filter == "Containers only":
                filtered = manifest_df[manifest_df["IS_LEAF"] == False]
            st.dataframe(filtered, hide_index=True)
