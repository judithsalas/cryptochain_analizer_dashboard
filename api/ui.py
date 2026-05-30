"""
UI utilities — Plotly engineering theme + Streamlit helpers.

Centralises visual styling so all modules share the same look:
GitHub-dark palette, JetBrains Mono for hex/numeric data,
Bitcoin orange used sparingly as accent.
"""

from __future__ import annotations

import datetime
import time
from pathlib import Path

import plotly.graph_objects as go
import plotly.io as pio
import streamlit as st

# ── Palette ────────────────────────────────────────────────────────────────
PALETTE = {
    "bg":         "#0d1117",
    "panel":      "#161b22",
    "border":     "#30363d",
    "text":       "#e6edf3",
    "muted":      "#7d8590",
    "accent":     "#f7931a",  # Bitcoin orange
    "ok":         "#3fb950",
    "warn":       "#d29922",
    "bad":        "#f85149",
    "info":       "#58a6ff",
    "purple":     "#d2a8ff",
    "cyan":       "#79c0ff",
    "green":      "#7ee787",
    "orange":     "#ffa657",
}

MONO = "JetBrains Mono, ui-monospace, SFMono-Regular, monospace"


# ── Plotly engineering theme ───────────────────────────────────────────────
def install_plotly_theme() -> None:
    """Register and activate a custom Plotly template named 'crypto_eng'."""
    grid = "rgba(125, 133, 144, 0.10)"
    axis = "rgba(125, 133, 144, 0.35)"

    template = go.layout.Template(
        layout=go.Layout(
            paper_bgcolor=PALETTE["panel"],
            plot_bgcolor=PALETTE["panel"],
            font=dict(family=MONO, size=11, color=PALETTE["text"]),
            title=dict(
                font=dict(family="Inter, sans-serif", size=13, color=PALETTE["text"]),
                x=0.01, xanchor="left", pad=dict(t=4, b=4),
            ),
            margin=dict(l=55, r=20, t=40, b=45),
            xaxis=dict(
                gridcolor=grid, zerolinecolor=axis, linecolor=axis,
                tickfont=dict(family=MONO, size=10, color=PALETTE["muted"]),
                title=dict(font=dict(family="Inter, sans-serif", size=11, color=PALETTE["muted"])),
                showspikes=False,
            ),
            yaxis=dict(
                gridcolor=grid, zerolinecolor=axis, linecolor=axis,
                tickfont=dict(family=MONO, size=10, color=PALETTE["muted"]),
                title=dict(font=dict(family="Inter, sans-serif", size=11, color=PALETTE["muted"])),
            ),
            legend=dict(
                bgcolor="rgba(13, 17, 23, 0.6)",
                bordercolor=PALETTE["border"], borderwidth=1,
                font=dict(family=MONO, size=10, color=PALETTE["text"]),
            ),
            colorway=[
                PALETTE["accent"], PALETTE["info"], PALETTE["green"],
                PALETTE["purple"], PALETTE["orange"], PALETTE["bad"],
            ],
            hoverlabel=dict(
                bgcolor=PALETTE["bg"], bordercolor=PALETTE["border"],
                font=dict(family=MONO, size=11, color=PALETTE["text"]),
            ),
        )
    )
    pio.templates["crypto_eng"] = template
    pio.templates.default = "crypto_eng"


# ── CSS injection ──────────────────────────────────────────────────────────
def inject_css() -> None:
    """Inject the project stylesheet once per session."""
    css_path = Path(__file__).resolve().parent.parent / "assets" / "style.css"
    if css_path.exists():
        st.markdown(f"<style>{css_path.read_text()}</style>", unsafe_allow_html=True)


# ── System bar (terminal-style header) ─────────────────────────────────────
def render_sysbar(latest_height: int | None = None,
                  api_latency_ms: float | None = None,
                  api_status: str = "OK") -> None:
    """Render the system-status bar shown at the top of every tab."""
    now = datetime.datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")
    height_str = f"{latest_height:,}" if latest_height is not None else "—"
    latency_str = f"{api_latency_ms:.0f} ms" if api_latency_ms is not None else "—"

    # Color-code the dot and the latency value
    if api_status == "ERR":
        dot_color = PALETTE["bad"]
        latency_color = PALETTE["bad"]
    elif api_status == "WARN":
        dot_color = PALETTE["warn"]
        latency_color = PALETTE["warn"]
    else:
        dot_color = PALETTE["ok"]
        # Latency-graded: green < 300 ms, amber < 800, red beyond
        if api_latency_ms is None:
            latency_color = PALETTE["muted"]
        elif api_latency_ms < 300:
            latency_color = PALETTE["ok"]
        elif api_latency_ms < 800:
            latency_color = PALETTE["warn"]
        else:
            latency_color = PALETTE["bad"]

    html = (
        "<style>@keyframes sysdot{0%,100%{opacity:1}50%{opacity:.45}}</style>"
        f"<div style='font-family:{MONO};font-size:0.78rem;color:{PALETTE['text']};"
        f"background:rgba(13,17,23,0.55);border:1px solid #30363d;"
        f"border-bottom:2px solid {dot_color};border-radius:6px;"
        f"padding:0.55rem 0.95rem;margin-bottom:1rem;"
        f"display:flex;gap:1.2rem;align-items:center;flex-wrap:wrap;'>"
        f"<span style='display:flex;align-items:center;gap:0.45rem;'>"
        f"<span style='width:7px;height:7px;border-radius:50%;background:{dot_color};"
        f"box-shadow:0 0 6px {dot_color};animation:sysdot 1.8s ease-in-out infinite;'></span>"
        f"<span style='color:{PALETTE['muted']};'>API ·</span>"
        f"<span>mempool.space</span></span>"
        f"<span style='color:#30363d;'>│</span>"
        f"<span><span style='color:{PALETTE['muted']};'>tip ·</span> <strong>{height_str}</strong></span>"
        f"<span style='color:#30363d;'>│</span>"
        f"<span><span style='color:{PALETTE['muted']};'>latency ·</span> "
        f"<strong style='color:{latency_color};'>{latency_str}</strong></span>"
        f"<span style='color:#30363d;'>│</span>"
        f"<span><span style='color:{PALETTE['muted']};'>utc ·</span> <strong>{now}</strong></span>"
        f"</div>"
    )
    st.markdown(html, unsafe_allow_html=True)


# ── Per-tab mini hero ──────────────────────────────────────────────────────
def module_hero(module_id: str, title: str, subtitle: str, color: str) -> None:
    """Compact banner at the top of every M1..M7 tab.

    Visual identity per module: vertical accent stripe + module id pill +
    title + subtitle. Keeps the page hierarchy consistent with M0's
    full-width hero while staying ~70 px tall.
    """
    html = (
        f"<div style='background:linear-gradient(135deg,#161b22 0%,#1c2129 100%);"
        f"border:1px solid #30363d;border-radius:6px;"
        f"padding:0.9rem 1.2rem 0.95rem 1.4rem;margin:0 0 1.2rem 0;"
        f"position:relative;overflow:hidden;display:flex;align-items:center;gap:1rem;'>"
        f"<div style='position:absolute;top:0;left:0;width:3px;height:100%;"
        f"background:linear-gradient(180deg,{color} 0%,transparent 100%);'></div>"
        f"<div style='font-family:{MONO};font-size:0.66rem;font-weight:600;"
        f"color:{color};background:rgba(13,17,23,0.5);"
        f"border:1px solid {color}55;border-radius:4px;"
        f"padding:0.18rem 0.5rem;letter-spacing:0.08em;'>{module_id}</div>"
        f"<div style='flex:1;'>"
        f"<div style=\"font-family:'Inter',sans-serif;font-size:1.05rem;"
        f"font-weight:700;color:{PALETTE['text']};line-height:1.15;"
        f"letter-spacing:-0.01em;\">{title}</div>"
        f"<div style='font-family:{MONO};font-size:0.74rem;color:{PALETTE['muted']};"
        f"margin-top:0.18rem;'>{subtitle}</div>"
        f"</div></div>"
    )
    st.markdown(html, unsafe_allow_html=True)


# ── Sidebar module health strip ────────────────────────────────────────────
def module_health_strip(api_status: str = "OK") -> None:
    """Sidebar mini-strip with one dot per module (M0..M7).

    Modules that hit the network (M0, M1, M3, M4, M6) inherit the API
    status; purely local ones (M2, M5, M7) are always green because they
    only need a header fetched once and then operate on hashlib-only.
    """
    network_modules = {"M0", "M1", "M3", "M4", "M6"}
    if api_status == "ERR":
        net_color = PALETTE["bad"]
        net_label = "API ERR"
    elif api_status == "WARN":
        net_color = PALETTE["warn"]
        net_label = "API SLOW"
    else:
        net_color = PALETTE["ok"]
        net_label = "all OK"

    rows = []
    descriptions = {
        "M0": "Executive overview",
        "M1": "PoW monitor",
        "M2": "Block header analyzer",
        "M3": "Difficulty history",
        "M4": "AI anomaly detector",
        "M5": "Merkle proof verifier",
        "M6": "51% attack model",
        "M7": "Attack lab · Monte Carlo",
    }
    for mod_id, desc in descriptions.items():
        color = net_color if mod_id in network_modules else PALETTE["ok"]
        rows.append(
            f"<div style='display:flex;align-items:center;gap:0.5rem;"
            f"font-family:{MONO};font-size:0.72rem;color:{PALETTE['text']};"
            f"padding:0.18rem 0;'>"
            f"<span style='width:6px;height:6px;border-radius:50%;background:{color};"
            f"box-shadow:0 0 4px {color};'></span>"
            f"<span style='color:{PALETTE['muted']};min-width:1.5rem;'>{mod_id}</span>"
            f"<span style='color:{PALETTE['text']};font-size:0.70rem;'>{desc}</span>"
            f"</div>"
        )

    st.markdown(
        f"<div style='font-family:{MONO};font-size:0.72rem;color:{PALETTE['muted']};"
        f"text-transform:uppercase;letter-spacing:0.08em;margin-bottom:0.4rem;'>"
        f"Module health · <span style='color:{net_color};'>{net_label}</span></div>"
        + "".join(rows),
        unsafe_allow_html=True,
    )


# ── Latency-instrumented call ──────────────────────────────────────────────
def timed(fn, *args, **kwargs):
    """Run fn(*args, **kwargs) and return (result, latency_ms)."""
    t0 = time.perf_counter()
    result = fn(*args, **kwargs)
    return result, (time.perf_counter() - t0) * 1000.0


# ── Section header ─────────────────────────────────────────────────────────
def section(title: str, kicker: str | None = None) -> None:
    """Render a small uppercase section header in monospace."""
    if kicker:
        st.markdown(
            f"<div style='font-family:{MONO}; color:#7d8590; "
            f"font-size:0.72rem; letter-spacing:0.08em; "
            f"text-transform:uppercase; margin-top:1.8rem; margin-bottom:0.25rem;'>"
            f"{kicker}</div>"
            f"<div style='font-family:Inter,sans-serif; color:#e6edf3; "
            f"font-size:1.0rem; font-weight:600; margin-bottom:0.5rem;'>"
            f"{title}</div>",
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            f"<h3>{title}</h3>", unsafe_allow_html=True
        )


# ── Hexdump rendering ──────────────────────────────────────────────────────
HEADER_FIELDS = [
    ("version",      0,  4, "hex-version"),
    ("prev_hash",    4, 36, "hex-prev"),
    ("merkle_root", 36, 68, "hex-merkle"),
    ("timestamp",   68, 72, "hex-time"),
    ("bits",        72, 76, "hex-bits"),
    ("nonce",       76, 80, "hex-nonce"),
]


def render_hexdump(header_hex: str) -> None:
    """Render the 80-byte block header as a coloured hexdump.

    Each byte is wrapped in a span keyed to its header field so the user
    sees the [version | prev | merkle | time | bits | nonce] structure."""
    raw = bytes.fromhex(header_hex)

    # Map each byte index to its CSS class
    class_at = [None] * len(raw)
    for _, start, end, css in HEADER_FIELDS:
        for i in range(start, end):
            class_at[i] = css

    lines = []
    bytes_per_line = 16
    for off in range(0, len(raw), bytes_per_line):
        offset_str = f"<span class='hex-offset'>{off:04x}</span>"
        chunks = []
        for j in range(bytes_per_line):
            i = off + j
            if i >= len(raw):
                break
            byte_str = f"{raw[i]:02x}"
            cls = class_at[i] or ""
            chunks.append(f"<span class='{cls}'>{byte_str}</span>")
            if j == 7:
                chunks.append(" ")
        lines.append(f"{offset_str}  {' '.join(chunks)}")

    legend = (
        "<div class='hex-legend'>"
        "<span><i style='background:#79c0ff'></i>version</span>"
        "<span><i style='background:#d2a8ff'></i>prev_hash</span>"
        "<span><i style='background:#ffa657'></i>merkle_root</span>"
        "<span><i style='background:#7ee787'></i>timestamp</span>"
        "<span><i style='background:#f85149'></i>bits</span>"
        "<span><i style='background:#ff7b72'></i>nonce</span>"
        "</div>"
    )

    html = "<div class='hexdump'>" + "<br/>".join(lines) + "</div>" + legend
    st.markdown(html, unsafe_allow_html=True)


# ── Apply theme on import ──────────────────────────────────────────────────
install_plotly_theme()
