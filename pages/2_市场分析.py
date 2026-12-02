"""页面 2 — 市场分析。"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import streamlit as st
from src.database import connect
from src.ui import load_data
from src.ui.pages import market_analysis
from src.ui.shared_sidebar import render_shared_sidebar, apply_shared_filters

st.set_page_config(page_title="市场分析 - Job Market Analytics", page_icon="📊", layout="wide")
DB_PATH = ROOT / "data" / "processed" / "jobs.db"


def main():
    conn = connect(DB_PATH)
    jobs_all = load_data(conn)
    conn.close()

    filters = render_shared_sidebar(jobs_all)
    st.session_state["filters"] = filters
    st.session_state["DB_PATH"] = DB_PATH

    market_analysis.render(jobs_all)


if __name__ == "__main__":
    main()
