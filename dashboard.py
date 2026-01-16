# dashboard.py
# Install:
#   pip install streamlit pandas plotly requests
#
# Run:
#   streamlit run dashboard.py

import pandas as pd
import requests
import streamlit as st
import plotly.express as px

SHEET_ID = "1-SdgcIE4MvgTWWPWbVVHpd9pOWbT-ObtwsMMEvZ6nQ8"

def sheet_csv_url(sheet_id: str, tab_name: str) -> str:
    # Works for publicly viewable sheets (or if your session has access).
    # Export a specific tab as CSV.
    return f"https://docs.google.com/spreadsheets/d/{sheet_id}/gviz/tq?tqx=out:csv&sheet={tab_name}"

@st.cache_data(ttl=30)
def load_tab(tab_name: str) -> pd.DataFrame:
    url = sheet_csv_url(SHEET_ID, tab_name)
    r = requests.get(url, timeout=20)
    if r.status_code != 200:
        raise RuntimeError(f"Failed to load tab '{tab_name}'. HTTP {r.status_code}")
    # Read CSV content
    from io import StringIO
    df = pd.read_csv(StringIO(r.text))
    # Normalize column names
    df.columns = [str(c).strip().lower() for c in df.columns]
    return df

def safe_col(df: pd.DataFrame, name: str) -> str | None:
    return name if name in df.columns else None

st.set_page_config(page_title="Masterplan Dashboard", layout="wide")
st.title("Masterplan Dashboard")

with st.sidebar:
    st.header("Settings")
    refresh = st.button("Refresh now")
    st.caption("Auto-refresh every ~30s (cache TTL).")

if refresh:
    st.cache_data.clear()

# Load data
try:
    program = load_tab("Program")
    catalog = load_tab("Catalog")
except Exception as e:
    st.error(
        "Could not load the Google Sheet tabs as CSV.\n\n"
        "Most common causes:\n"
        "1) Sheet isn't publicly viewable (or tab access is restricted)\n"
        "2) Tab name differs (e.g., 'Program ' with a space)\n\n"
        f"Error: {e}"
    )
    st.stop()

# Expected columns from your Program tab include:
# day, index, type, segment, air, duration, status, file  (seen in your sheet) :contentReference[oaicite:2]{index=2}
p_day      = safe_col(program, "day")
p_type     = safe_col(program, "type")
p_segment  = safe_col(program, "segment")
p_air      = safe_col(program, "air")
p_duration = safe_col(program, "duration")
p_status   = safe_col(program, "status")
p_file     = safe_col(program, "file")

c_category = safe_col(catalog, "category")
c_producer = safe_col(catalog, "producer")
c_status   = safe_col(catalog, "status")
c_segment  = safe_col(catalog, "segment")
c_duration = safe_col(catalog, "duration")

# Filters
f1, f2, f3, f4 = st.columns([1, 1, 1, 2])

day_val = "All"
if p_day:
    days = sorted([x for x in program[p_day].dropna().unique().tolist()])
    day_val = f1.selectbox("Day", ["All"] + days)

prog_status_val = "All"
if p_status:
    statuses = sorted([x for x in program[p_status].dropna().unique().tolist()])
    prog_status_val = f2.selectbox("Program Status", ["All"] + statuses)

cat_val = "All"
if c_category:
    cats = sorted([x for x in catalog[c_category].dropna().unique().tolist()])
    cat_val = f3.selectbox("Catalog Category", ["All"] + cats)

q = f4.text_input("Search (segment/file/producer)", "").strip().lower()

prog_view = program.copy()
cat_view = catalog.copy()

if p_day and day_val != "All":
    prog_view = prog_view[prog_view[p_day] == day_val]

if p_status and prog_status_val != "All":
    prog_view = prog_view[prog_view[p_status] == prog_status_val]

if c_category and cat_val != "All":
    cat_view = cat_view[cat_view[c_category] == cat_val]

if q:
    def contains(df, col):
        return df[col].astype(str).str.lower().str.contains(q, na=False)

    prog_mask = False
    for col in [p_segment, p_file, p_status, p_type]:
        if col:
            prog_mask = prog_mask | contains(prog_view, col)
    prog_view = prog_view[prog_mask]

    cat_mask = False
    for col in [c_segment, c_producer, c_category, c_status]:
        if col:
            cat_mask = cat_mask | contains(cat_view, col)
    cat_view = cat_view[cat_mask]

# KPIs row
k1, k2, k3, k4 = st.columns(4)
if p_status:
    total_items = len(prog_view)
    verified = (prog_view[p_status].astype(str).str.lower() == "verified").sum()
    in_progress = (prog_view[p_status].astype(str).str.lower() == "in progress").sum()
    submitted = (prog_view[p_status].astype(str).str.lower() == "submitted").sum()
    k1.metric("Program Items", total_items)
    k2.metric("Verified", int(verified))
    k3.metric("In Progress", int(in_progress))
    k4.metric("Submitted", int(submitted))

# 2x2 dashboard panels
tl, tr = st.columns(2)
bl, br = st.columns(2)

with tl:
    st.subheader("Program Status Breakdown")
    if p_status:
        sc = prog_view[p_status].astype(str).value_counts().reset_index()
        sc.columns = ["status", "count"]
        fig = px.pie(sc, names="status", values="count")
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("Missing Program.status column.")

with tr:
    st.subheader("On-Air / Upcoming (Program)")
    cols = [c for c in [p_type, p_segment, p_air, p_duration, p_status, p_file] if c]
    if cols:
        # simple sort by air if present
        view = prog_view.copy()
        if p_air:
            view["_air_sort"] = pd.to_datetime(view[p_air].astype(str), errors="coerce")
            view = view.sort_values("_air_sort", na_position="last")
        st.dataframe(view[cols].head(15), use_container_width=True, height=360)
    else:
        st.info("No usable Program columns found.")

with bl:
    st.subheader("Catalog Breakdown")
    if c_category:
        cc = cat_view[c_category].astype(str).value_counts().reset_index()
        cc.columns = ["category", "count"]
        fig = px.bar(cc, x="category", y="count")
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("Missing Catalog.category column.")

with br:
    st.subheader("Producer Load (Open Items)")
    if c_producer and c_status:
        open_items = cat_view[cat_view[c_status].astype(str).str.lower() != "verified"]
        load = open_items[c_producer].astype(str).value_counts().reset_index()
        load.columns = ["producer", "open_items"]
        fig = px.bar(load, x="producer", y="open_items")
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("Need Catalog.producer and Catalog.status columns.")

with st.expander("Debug: Raw tables (filtered)"):
    st.write("Program (filtered)")
    st.dataframe(prog_view, use_container_width=True)
    st.write("Catalog (filtered)")
    st.dataframe(cat_view, use_container_width=True)
