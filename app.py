import streamlit as st
import pandas as pd
import io
import zipfile
import re

st.set_page_config(page_title="CSV Data Analyzer", page_icon="📊", layout="wide")

# ── Custom CSS ───────────────────────────────────────────────────────────────
st.markdown("""
<style>
    .main-header {
        font-size: 2.2rem;
        font-weight: 700;
        color: #1f77b4;
        margin-bottom: 0.2rem;
    }
    .sub-header {
        font-size: 1rem;
        color: #666;
        margin-bottom: 1.5rem;
    }
    .metric-card {
        background: #f8f9fa;
        border-radius: 12px;
        padding: 1rem;
        text-align: center;
        border: 1px solid #e9ecef;
    }
    .metric-value {
        font-size: 1.8rem;
        font-weight: 700;
        color: #212529;
    }
    .metric-label {
        font-size: 0.85rem;
        color: #6c757d;
        margin-top: 0.2rem;
    }
    .rule-card {
        background: #ffffff;
        border: 1px solid #dee2e6;
        border-radius: 8px;
        padding: 0.75rem 1rem;
        margin-bottom: 0.5rem;
    }
    .stButton>button {
        border-radius: 8px;
    }
    .preview-table {
        font-size: 0.85rem;
    }
    div[data-testid="stFileUploader"] {
        padding: 1.5rem;
        border: 2px dashed #1f77b4;
        border-radius: 12px;
        background: #f0f7ff;
    }
</style>
""", unsafe_allow_html=True)

# ── Default Rules ────────────────────────────────────────────────────────────
DEFAULT_RULES = [
    {"name": "Eco", "prefix": "0", "color": "#28a745", "icon": "🌿"},
    {"name": "Couriers", "prefix": "XINV", "color": "#fd7e14", "icon": "🚚"},
    {"name": "Central", "prefix": "CINV", "color": "#007bff", "icon": "🏢"},
    {"name": "London", "prefix": "LINV", "color": "#dc3545", "icon": "🎡"},
]

# ── Session State ────────────────────────────────────────────────────────────
if "rules" not in st.session_state:
    st.session_state.rules = [r.copy() for r in DEFAULT_RULES]
if "df" not in st.session_state:
    st.session_state.df = None
if "results" not in st.session_state:
    st.session_state.results = None
if "analyzed" not in st.session_state:
    st.session_state.analyzed = False

# ── Header ───────────────────────────────────────────────────────────────────
st.markdown('<div class="main-header">📊 CSV Data Analyzer & Sorter</div>', unsafe_allow_html=True)
st.markdown('<div class="sub-header">Drop a raw CSV file. The system auto-sorts rows into categories based on prefix rules.</div>', unsafe_allow_html=True)

# ── File Upload ──────────────────────────────────────────────────────────────
uploaded_file = st.file_uploader(
    "📁 Drag & drop your CSV file here, or click to browse",
    type=["csv"],
    accept_multiple_files=False,
)

# ── Load Data ────────────────────────────────────────────────────────────────
if uploaded_file is not None:
    try:
        df = pd.read_csv(uploaded_file)
        st.session_state.df = df
        st.session_state.analyzed = False
        st.session_state.results = None
    except pd.errors.EmptyDataError:
        st.error("❌ The uploaded CSV file is empty. Please upload a valid CSV file.")
        st.stop()
    except Exception as e:
        st.error(f"❌ Error reading file: {e}")
        st.stop()

# ── Main Interface (only if data loaded) ─────────────────────────────────────
if st.session_state.df is not None:
    df = st.session_state.df

    with st.container():
        st.subheader("🔍 Data Preview")
        st.dataframe(df.head(20), use_container_width=True, height=320)
        st.caption(f"**Total rows:** {len(df):,}  |  **Columns:** {len(df.columns)}")

    st.divider()

    # ── Configuration Panel ──────────────────────────────────────────────────
    st.subheader("⚙️ Configuration")

    col_left, col_right = st.columns([1, 1])

    with col_left:
        st.markdown("**Target Column**")
        columns = df.columns.tolist()

        # Auto-detect likely invoice/reference column
        default_col_idx = 0
        likely_names = ["invoice", "inv", "ref", "reference", "id", "number", "order", "tracking"]
        for i, col in enumerate(columns):
            if any(name in col.lower() for name in likely_names):
                default_col_idx = i
                break

        target_col = st.selectbox(
            "Select the column containing identifiers to match on:",
            columns,
            index=default_col_idx,
            label_visibility="collapsed",
        )

        case_sensitive = st.toggle("Case-sensitive matching", value=False)

    with col_right:
        st.markdown("**Sorting Rules**")
        st.caption("Define prefix rules. Rows are matched in order; first match wins. Unmatched rows go to 'Other'.")

        rules = st.session_state.rules

        for idx, rule in enumerate(rules):
            c1, c2, c3, c4 = st.columns([0.5, 2, 2.5, 0.5])
            with c1:
                st.text_input("Icon", value=rule["icon"], key=f"icon_{idx}", label_visibility="collapsed")
            with c2:
                st.text_input("Name", value=rule["name"], key=f"name_{idx}", label_visibility="collapsed")
            with c3:
                st.text_input("Starts with", value=rule["prefix"], key=f"prefix_{idx}", label_visibility="collapsed")
            with c4:
                if st.button("🗑️", key=f"del_{idx}"):
                    st.session_state.rules.pop(idx)
                    st.rerun()

        if st.button("➕ Add Rule", use_container_width=True):
            st.session_state.rules.append({"name": "New", "prefix": "", "color": "#6c757d", "icon": "📁"})
            st.rerun()

    # Gather current rules from widgets
    current_rules = []
    for idx in range(len(st.session_state.rules)):
        icon = st.session_state.get(f"icon_{idx}", "📁")
        name = st.session_state.get(f"name_{idx}", f"Rule {idx+1}")
        prefix = st.session_state.get(f"prefix_{idx}", "")
        color = st.session_state.rules[idx].get("color", "#6c757d")
        current_rules.append({"name": name, "prefix": prefix, "color": color, "icon": icon})

    st.divider()

    # ── Analyze Button ───────────────────────────────────────────────────────
    analyze_btn = st.button("🔍 Analyze & Sort Data", type="primary", use_container_width=True)

    if analyze_btn:
        with st.spinner("Processing data..."):
            # Normalize column data
            col_data = df[target_col].astype(str).str.strip().fillna('')
            if not case_sensitive:
                col_data = col_data.str.upper()

            results = {}
            matched_mask = pd.Series([False] * len(df), index=df.index)

            for rule in current_rules:
                prefix = rule["prefix"]
                if not prefix:
                    continue
                check_prefix = prefix if case_sensitive else prefix.upper()
                mask = col_data.str.startswith(check_prefix) & ~matched_mask
                results[rule["name"]] = {
                    "df": df[mask].copy(),
                    "rule": rule,
                    "count": mask.sum(),
                }
                matched_mask |= mask

            # Other
            other_mask = ~matched_mask
            results["Other"] = {
                "df": df[other_mask].copy(),
                "rule": {"name": "Other", "prefix": "", "color": "#6c757d", "icon": "❓"},
                "count": other_mask.sum(),
            }

            st.session_state.results = results
            st.session_state.analyzed = True

    # ── Results ──────────────────────────────────────────────────────────────
    if st.session_state.analyzed and st.session_state.results:
        results = st.session_state.results

        st.subheader("📈 Results Summary")

        # Summary cards
        total_categories = len(results)
        cols = st.columns(min(total_categories, 5))
        idx = 0
        for name, info in results.items():
            rule = info["rule"]
            count = info["count"]
            with cols[idx % len(cols)]:
                st.markdown(f"""
                <div class="metric-card" style="border-top: 4px solid {rule['color']};">
                    <div class="metric-value">{count:,}</div>
                    <div class="metric-label">{rule['icon']} {name} <code>{rule['prefix']}</code></div>
                </div>
                """, unsafe_allow_html=True)
            idx += 1

        st.divider()
        st.subheader("📂 Download Refined Data")

        # Download individual CSVs + ZIP
        zip_buffer = io.BytesIO()
        with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zf:
            for name, info in results.items():
                sub_df = info["df"]
                if len(sub_df) > 0:
                    filename = re.sub(r'[^\w\-]', '_', name.lower()) + "_data.csv"
                    csv_bytes = sub_df.to_csv(index=False).encode("utf-8")
                    zf.writestr(filename, csv_bytes)

        dl_col1, dl_col2 = st.columns([1, 1])
        with dl_col1:
            st.download_button(
                label="📦 Download All as ZIP",
                data=zip_buffer.getvalue(),
                file_name="refined_sorted_data.zip",
                mime="application/zip",
                use_container_width=True,
                type="primary",
            )

        with dl_col2:
            # Generate a combined summary CSV
            summary_rows = []
            for name, info in results.items():
                summary_rows.append({
                    "Category": name,
                    "Prefix Rule": info["rule"]["prefix"],
                    "Row Count": info["count"],
                })
            summary_df = pd.DataFrame(summary_rows)
            st.download_button(
                label="📋 Download Summary CSV",
                data=summary_df.to_csv(index=False).encode("utf-8"),
                file_name="sorting_summary.csv",
                mime="text/csv",
                use_container_width=True,
            )

        # ── Detailed Previews ──────────────────────────────────────────────
        st.divider()
        st.subheader("🔎 Detailed Previews")

        preview_tabs = st.tabs([f"{info['rule']['icon']} {name} ({info['count']:,})" for name, info in results.items()])

        for tab, (name, info) in zip(preview_tabs, results.items()):
            with tab:
                sub_df = info["df"]
                if len(sub_df) == 0:
                    st.info("No rows matched this category.")
                else:
                    st.dataframe(sub_df, use_container_width=True, height=350)
                    st.caption(f"Showing all **{len(sub_df):,}** rows for **{name}**")

                    # Individual download
                    csv_data = sub_df.to_csv(index=False).encode("utf-8")
                    safe_name = re.sub(r'[^\w\-]', '_', name.lower())
                    st.download_button(
                        label=f"⬇️ Download {name}.csv",
                        data=csv_data,
                        file_name=f"{safe_name}_data.csv",
                        mime="text/csv",
                        key=f"dl_{name}",
                    )

else:
    # No file uploaded yet — show instructions
    st.info("👆 Upload a CSV file above to get started.")

    with st.expander("ℹ️ How it works"):
        st.markdown("""
        1. **Upload** your raw CSV file using the drop zone above.
        2. **Select** the column that contains invoice IDs, references, or tracking numbers.
        3. **Configure rules** — by default it separates:
           - 🌿 **Eco** → starts with `0`
           - 🚚 **Couriers** → starts with `XINV`
           - 🏢 **Central** → starts with `CINV`
           - 🎡 **London** → starts with `LINV`
        4. **Add, edit, or remove** rules to match your exact needs.
        5. Click **Analyze & Sort Data** — the system instantly categorizes every row.
        6. **Download** individual CSVs or a bundled ZIP file.
        """)
