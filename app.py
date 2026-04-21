import streamlit as st
import pandas as pd
import io
import zipfile
import re
from datetime import datetime

st.set_page_config(page_title="CSV Data Analyzer", page_icon="📊", layout="wide")

st.markdown("""
<style>
    .block-container { padding-top: 1.5rem; }
    .main-header { font-size: 2rem; font-weight: 700; color: #1e3a5f; margin-bottom: 0.2rem; }
    .sub-header { font-size: 0.9rem; color: #64748b; margin-bottom: 1.5rem; }
    .kpi-card { background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 1rem; text-align: center; }
    .kpi-value { font-size: 1.6rem; font-weight: 700; color: #0f172a; }
    .kpi-label { font-size: 0.7rem; color: #64748b; font-weight: 600; text-transform: uppercase; margin-top: 0.2rem; }
    .section-title { font-size: 0.8rem; font-weight: 600; color: #475569; text-transform: uppercase; letter-spacing: 0.05em; margin: 1.5rem 0 0.75rem 0; padding-bottom: 0.4rem; border-bottom: 1px solid #e2e8f0; }
    .cat-card { border: 1px solid #e2e8f0; border-radius: 8px; padding: 1rem; text-align: center; border-top: 3px solid var(--color); }
    #MainMenu, footer, header { visibility: hidden; }
</style>
""", unsafe_allow_html=True)

DEFAULT_RULES = [
    {"name": "Eco", "prefix": "0", "color": "#10b981"},
    {"name": "Couriers", "prefix": "XINV", "color": "#f59e0b"},
    {"name": "Central", "prefix": "CINV", "color": "#3b82f6"},
    {"name": "London", "prefix": "LINV", "color": "#6366f1"},
]

if "rules" not in st.session_state:
    st.session_state.rules = [r.copy() for r in DEFAULT_RULES]
if "df" not in st.session_state:
    st.session_state.df = None
if "results" not in st.session_state:
    st.session_state.results = None
if "analyzed" not in st.session_state:
    st.session_state.analyzed = False

with st.sidebar:
    st.markdown("### ⚙️ Rules")
    st.caption("Top-to-bottom order. First match wins.")
    for idx, rule in enumerate(st.session_state.rules):
        c1, c2 = st.columns([4, 1])
        with c1:
            st.text_input("Name", value=rule["name"], key=f"name_{idx}", label_visibility="collapsed")
        with c2:
            if st.button("🗑️", key=f"del_{idx}"):
                st.session_state.rules.pop(idx)
                st.rerun()
        p_col, clr_col = st.columns([3, 1])
        with p_col:
            st.text_input("Prefix", value=rule["prefix"], key=f"prefix_{idx}", label_visibility="collapsed")
        with clr_col:
            st.color_picker("Colour", value=rule["color"], key=f"color_{idx}", label_visibility="collapsed")
        st.markdown("---")
    if st.button("➕ Add Rule", use_container_width=True):
        st.session_state.rules.append({"name": "New", "prefix": "", "color": "#64748b"})
        st.rerun()

    current_rules = []
    for idx in range(len(st.session_state.rules)):
        name = st.session_state.get(f"name_{idx}", f"Rule {idx+1}")
        prefix = st.session_state.get(f"prefix_{idx}", "")
        color = st.session_state.get(f"color_{idx}", st.session_state.rules[idx].get("color", "#64748b"))
        current_rules.append({"name": name, "prefix": prefix, "color": color})

st.markdown('<div class="main-header">📊 CSV Data Analyzer</div>', unsafe_allow_html=True)
st.markdown('<div class="sub-header">Upload a CSV, select a column, define prefix rules, and export categorized data.</div>', unsafe_allow_html=True)

if st.session_state.df is None:
    uploaded_file = st.file_uploader("📁 Upload CSV", type=["csv"], label_visibility="collapsed")
    if uploaded_file is not None:
        try:
            st.session_state.df = pd.read_csv(uploaded_file)
            st.session_state.analyzed = False
            st.session_state.results = None
            st.rerun()
        except Exception as e:
            st.error(f"Error reading file: {e}")
    else:
        st.info("👆 Upload a CSV file to get started.")

if st.session_state.df is not None:
    df = st.session_state.df

    null_count = int(df.isnull().sum().sum())
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        st.markdown(f'<div class="kpi-card"><div class="kpi-value">{len(df):,}</div><div class="kpi-label">Rows</div></div>', unsafe_allow_html=True)
    with c2:
        st.markdown(f'<div class="kpi-card"><div class="kpi-value">{len(df.columns)}</div><div class="kpi-label">Columns</div></div>', unsafe_allow_html=True)
    with c3:
        st.markdown(f'<div class="kpi-card"><div class="kpi-value">{df.memory_usage(deep=True).sum()/1024:.1f}</div><div class="kpi-label">Size KB</div></div>', unsafe_allow_html=True)
    with c4:
        null_color = "#ef4444" if null_count > 0 else "#10b981"
        st.markdown(f'<div class="kpi-card"><div class="kpi-value" style="color:{null_color};">{null_count:,}</div><div class="kpi-label">Null Cells</div></div>', unsafe_allow_html=True)

    with st.expander("🔍 Preview", expanded=True):
        st.dataframe(df, height=280, hide_index=True)

    st.markdown('<div class="section-title">Settings</div>', unsafe_allow_html=True)
    columns = df.columns.tolist()
    default_col_idx = next((i for i, c in enumerate(columns) if any(n in c.lower() for n in ["invoice", "inv", "ref", "id", "callsign", "type"])), 0)
    cfg1, cfg2 = st.columns([2, 1])
    with cfg1:
        target_col = st.selectbox("Target Column", columns, index=default_col_idx)
    with cfg2:
        case_sensitive = st.toggle("Case-sensitive", value=False)

    if st.button("🔍 Analyze & Sort", type="primary", use_container_width=True):
        with st.spinner("Processing..."):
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
                results[rule["name"]] = {"df": df[mask].copy(), "rule": rule, "count": mask.sum()}
                matched_mask |= mask

            other_mask = ~matched_mask
            results["Other"] = {"df": df[other_mask].copy(), "rule": {"name": "Other", "prefix": "", "color": "#64748b"}, "count": other_mask.sum()}
            st.session_state.results = results
            st.session_state.analyzed = True
            st.rerun()

    if st.session_state.analyzed and st.session_state.results:
        results = st.session_state.results
        st.markdown('<div class="section-title">Results</div>', unsafe_allow_html=True)

        matched_total = sum(info["count"] for name, info in results.items() if name != "Other")
        other_count = results.get("Other", {}).get("count", 0)

        rc1, rc2, rc3, rc4 = st.columns(4)
        with rc1:
            st.markdown(f'<div class="kpi-card" style="border-left:3px solid #0f172a;"><div class="kpi-value">{len(results)-1 if other_count==0 else len(results)}</div><div class="kpi-label">Categories</div></div>', unsafe_allow_html=True)
        with rc2:
            st.markdown(f'<div class="kpi-card" style="border-left:3px solid #10b981;"><div class="kpi-value">{matched_total:,}</div><div class="kpi-label">Matched</div></div>', unsafe_allow_html=True)
        with rc3:
            pct = (matched_total/len(df)*100) if len(df)>0 else 0
            st.markdown(f'<div class="kpi-card" style="border-left:3px solid #3b82f6;"><div class="kpi-value">{pct:.1f}%</div><div class="kpi-label">Coverage</div></div>', unsafe_allow_html=True)
        with rc4:
            color = '#ef4444' if other_count>0 else '#10b981'
            st.markdown(f'<div class="kpi-card" style="border-left:3px solid {color};"><div class="kpi-value">{other_count:,}</div><div class="kpi-label">Unmatched</div></div>', unsafe_allow_html=True)

        st.markdown('<div class="section-title">Categories</div>', unsafe_allow_html=True)
        cat_cols = st.columns(min(len(results), 5))
        for i, (name, info) in enumerate(results.items()):
            rule = info["rule"]
            count = info["count"]
            pct = (count/len(df)*100) if len(df)>0 else 0
            with cat_cols[i % len(cat_cols)]:
                st.markdown(f'<div class="cat-card" style="--color:{rule["color"]};"><div style="font-size:1.3rem;font-weight:700;color:{rule["color"]};">{count:,}</div><div style="font-size:0.8rem;font-weight:600;color:#334155;">{name}</div><div style="font-size:0.7rem;color:#94a3b8;">{pct:.1f}% · {rule["prefix"]}</div></div>', unsafe_allow_html=True)

        st.markdown('<div class="section-title">Export</div>', unsafe_allow_html=True)

        # ── Sort options ──────────────────────────────────────────────────────
        sort_cols_options = [""] + df.columns.tolist()
        sx1, sx2 = st.columns([2, 1])
        with sx1:
            sort_col_export = st.selectbox("Sort exported CSVs by column", sort_cols_options, index=0, key="sort_col_export")
        with sx2:
            sort_asc = st.radio("Order", ["Ascending", "Descending"], horizontal=True, key="sort_order") == "Ascending"

        def apply_sort(frame):
            if sort_col_export and sort_col_export in frame.columns:
                return frame.sort_values(by=sort_col_export, ascending=sort_asc, ignore_index=True)
            return frame

        zip_buffer = io.BytesIO()
        csv_files = {}
        with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zf:
            for name, info in results.items():
                sub_df = apply_sort(info["df"])
                if len(sub_df) > 0:
                    filename = re.sub(r'[^\w\-]', '_', name.lower()) + "_data.csv"
                    csv_bytes = sub_df.to_csv(index=False).encode("utf-8")
                    zf.writestr(filename, csv_bytes)
                    csv_files[name] = {"data": csv_bytes, "filename": filename, "rule": info["rule"], "count": len(sub_df)}

        d1, d2 = st.columns([1, 1])
        ts = datetime.now().strftime('%Y%m%d_%H%M%S')
        with d1:
            st.download_button("📦 Download ZIP", data=zip_buffer.getvalue(), file_name=f"data_{ts}.zip", mime="application/zip", use_container_width=True, type="primary")
        with d2:
            summary_df = pd.DataFrame([{"Category": n, "Prefix": i["rule"]["prefix"], "Rows": i["count"]} for n, i in results.items()])
            st.download_button("📋 Summary CSV", data=summary_df.to_csv(index=False).encode("utf-8"), file_name=f"summary_{ts}.csv", mime="text/csv", use_container_width=True)

        st.markdown('<div class="section-title">Individual Files</div>', unsafe_allow_html=True)
        dl_cols = st.columns(min(len(csv_files), 4))
        for i, (name, fi) in enumerate(csv_files.items()):
            with dl_cols[i % len(dl_cols)]:
                st.download_button(f"{name} ({fi['count']:,})", data=fi["data"], file_name=fi["filename"], mime="text/csv", use_container_width=True, key=f"dl_{name}")

        st.markdown('<div class="section-title">Previews</div>', unsafe_allow_html=True)
        tabs = st.tabs([f"{name} ({info['count']:,})" for name, info in results.items()])
        for tab, (name, info) in zip(tabs, results.items()):
            with tab:
                sub_df = info["df"]
                if len(sub_df) == 0:
                    st.info("No rows matched.")
                else:
                    st.dataframe(sub_df, height=300, hide_index=True)
                    st.caption(f"{len(sub_df):,} rows · Prefix: `{info['rule']['prefix']}`")
