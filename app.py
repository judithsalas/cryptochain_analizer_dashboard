"""
CryptoChain Analyzer Dashboard — entry point.

Engineering-grade dashboard for live Bitcoin cryptographic metrics.
Connects to the Mempool.space public API (no key required).

Structure:
    M0  Executive Overview             — security score + landing snapshot
    M1  Proof of Work Monitor          — difficulty, hashrate, KS test, nonce
    M2  Block Header Analyzer          — 80-byte hexdump + local PoW + Avalanche Lab
    M3  Difficulty History             — retarget timeline + ARIMA forecast
    M4  AI Anomaly Detector            — Exp(λ) model + Q-Q + KS + ROC/F1
    M5  Merkle Proof Verifier          — SHA256d path verification
    M6  51%-Attack Security Score      — Nakamoto §11 attack model
    M7  Attack Lab                     — MC double-spend + reorg + selfish mining

Author: Judith Salas — UAX Cryptography 2025/26 (Prof. Jorge Calvo)
"""

import streamlit as st
from streamlit_autorefresh import st_autorefresh

from api.blockchain_client import get_latest_block_height
from api.ui import inject_css, module_health_strip, render_sysbar, timed
from modules.m0_overview import render as render_m0
from modules.m1_pow_monitor import render as render_m1
from modules.m2_block_header import render as render_m2
from modules.m3_difficulty_history import render as render_m3
from modules.m4_ai_component import render as render_m4
from modules.m5_merkle_verifier import render as render_m5
from modules.m6_security_score import render as render_m6
from modules.m7_attack_lab import render as render_m7

# ── Page config ───────────────────────────────────────────────────────────
st.set_page_config(
    page_title="CryptoChain Analyzer",
    page_icon="◆",
    layout="wide",
    initial_sidebar_state="expanded",
)

inject_css()

# ── Sidebar ────────────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown(
        "<div style='font-family:Inter,sans-serif; font-size:1.1rem; "
        "font-weight:600; color:#e6edf3; letter-spacing:-0.01em;'>"
        "CryptoChain Analyzer</div>"
        "<div style='font-family:JetBrains Mono,monospace; font-size:0.72rem; "
        "color:#7d8590; margin-bottom:1rem;'>"
        "Bitcoin · live cryptographic metrics</div>",
        unsafe_allow_html=True,
    )
    st.divider()

    st.markdown(
        "<div style='font-family:JetBrains Mono,monospace; font-size:0.72rem; "
        "color:#7d8590; text-transform:uppercase; letter-spacing:0.08em;'>"
        "Operator</div>",
        unsafe_allow_html=True,
    )
    st.markdown(
        "<div style='font-family:JetBrains Mono,monospace; font-size:0.82rem; "
        "color:#e6edf3;'>Judith Salas</div>"
        "<div style='font-family:JetBrains Mono,monospace; font-size:0.74rem; "
        "color:#7d8590;'>@judithsalas · UAX 2025/26</div>",
        unsafe_allow_html=True,
    )
    st.divider()

    st.markdown(
        "<div style='font-family:JetBrains Mono,monospace; font-size:0.72rem; "
        "color:#7d8590; text-transform:uppercase; letter-spacing:0.08em; "
        "margin-bottom:0.4rem;'>Refresh</div>",
        unsafe_allow_html=True,
    )

    auto_refresh = st.toggle("Auto-refresh", value=True)
    refresh_interval = st.select_slider(
        "Interval",
        options=[30, 60, 120, 300],
        value=60,
        format_func=lambda x: f"{x}s",
    )

    if auto_refresh:
        count = st_autorefresh(interval=refresh_interval * 1000, key="autorefresh")
        st.caption(f"refresh #{count:04d} · every {refresh_interval}s")

    st.divider()

    # Module health strip — will be filled with real status after the sysbar probe
    health_placeholder = st.empty()

    st.divider()

    st.markdown(
        "<div style='font-family:JetBrains Mono,monospace; font-size:0.72rem; "
        "color:#7d8590; text-transform:uppercase; letter-spacing:0.08em;'>"
        "Data source</div>"
        "<div style='font-family:JetBrains Mono,monospace; font-size:0.78rem; "
        "color:#e6edf3; margin-top:0.2rem;'>"
        "<a href='https://mempool.space/docs/api/rest' "
        "style='color:#58a6ff; text-decoration:none;'>"
        "mempool.space/api</a></div>"
        "<div style='font-family:JetBrains Mono,monospace; font-size:0.72rem; "
        "color:#7d8590;'>no auth · public endpoint</div>",
        unsafe_allow_html=True,
    )

    st.divider()
    st.markdown(
        "<div style='font-family:JetBrains Mono,monospace; font-size:0.72rem; "
        "color:#484f58; line-height:1.6;'>"
        "Cryptography · UAX 2025/26<br/>"
        "Prof. Jorge Calvo<br/>"
        "<br/>"
        "Built with Python · Streamlit<br/>"
        "Plotly · scipy · hashlib"
        "</div>",
        unsafe_allow_html=True,
    )

# ── Header / system bar ───────────────────────────────────────────────────
st.title("CryptoChain Analyzer")
st.markdown(
    "<div style='color:#7d8590; font-family:JetBrains Mono,monospace; "
    "font-size:0.82rem; margin-top:-0.5rem; margin-bottom:1rem;'>"
    "Live cryptographic metrics over the Bitcoin network — "
    "SHA-256, Proof of Work, Merkle commitments, attack economics."
    "</div>",
    unsafe_allow_html=True,
)

# Probe the API once for the system bar
try:
    tip_height, latency = timed(get_latest_block_height)
    api_status = "OK" if latency < 800 else "WARN"
    render_sysbar(latest_height=tip_height, api_latency_ms=latency,
                  api_status=api_status)
except Exception as exc:  # pragma: no cover — UI-level fallback
    api_status = "ERR"
    render_sysbar(latest_height=None, api_latency_ms=None, api_status="ERR")
    st.warning(f"API unreachable — falling back to cached data when possible. ({exc})")

# Update the sidebar health strip with the live API status
with health_placeholder.container():
    module_health_strip(api_status=api_status)

# ── Tabs ───────────────────────────────────────────────────────────────────
tabs = st.tabs([
    "M0 · OVERVIEW",
    "M1 · PoW MONITOR",
    "M2 · BLOCK HEADER",
    "M3 · DIFFICULTY",
    "M4 · AI · ANOMALY",
    "M5 · MERKLE PROOF",
    "M6 · 51% ATTACK",
    "M7 · ATTACK LAB",
])

with tabs[0]:
    render_m0()

with tabs[1]:
    render_m1()

with tabs[2]:
    render_m2()

with tabs[3]:
    render_m3()

with tabs[4]:
    render_m4()

with tabs[5]:
    render_m5()

with tabs[6]:
    render_m6()

with tabs[7]:
    render_m7()
