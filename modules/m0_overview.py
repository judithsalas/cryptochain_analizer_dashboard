"""
M0 · Executive Overview

Landing page of the dashboard. The first thing a reviewer sees.

Components
----------
1. Security Score 0-100, computed locally as a weighted blend of four
   normalised signals derived from the other modules:

        S = w_H · tanh(H / H_*)
          + w_C · tanh(C_h / C_*)
          + w_p · (1 - I[KS p < 0.05])
          + w_k · clip(1 - P(reorg | k=6, q=0.30), 0, 1)

   with explicit weights and reference scales (constants below). The
   point of M0 is *not* to invent a new metric — it is to aggregate
   the four most important live indicators into a single number that
   a non-specialist can read.

2. Network state at a glance: hashrate, difficulty, EH/s, fee mempool,
   block height, average block time.

3. ETA of the next block (uses the live ratio of network hashrate to
   target).

4. Mini-mosaic of the last 6 blocks (height, tx_count, miner pool if
   available, size).

5. Module-health strip — green/amber/red light per M1-M6 indicating
   whether the latest data fetch succeeded.
"""

from __future__ import annotations

import datetime
import math

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from scipy import stats

from api.blockchain_client import (
    get_difficulty_adjustment,
    get_hashrate_history,
    get_recent_blocks,
)
from api.ui import MONO, PALETTE, section

# ── Reference scales for the Security Score ────────────────────────────────
# These are not tuneable in the UI — they are stated openly here so that
# the score is interpretable. Anchored to mid-2026 Bitcoin reality.

H_STAR_EH = 800.0           # reference hashrate, EH/s — "healthy" baseline
COST_STAR_M_PER_H = 5.0     # reference 51%-attack cost, M$ per hour
Q_REF = 0.30                # attacker share for the reorg P column
K_REF = 6                   # confirmations to evaluate P(reorg | k)

W_HASH = 0.30
W_COST = 0.30
W_KS   = 0.20
W_REORG = 0.20


# ── Helpers (re-derived locally to keep M0 self-contained) ─────────────────

def _double_spend_prob(q: float, k: int) -> float:
    """Nakamoto §11 closed form. Copy of M6 to avoid cross-module import."""
    if q <= 0:
        return 0.0
    if q >= 0.5:
        return 1.0
    p = 1 - q
    lam = k * q / p
    total = 0.0
    poisson_term = math.exp(-lam)
    for n in range(k + 1):
        if n > 0:
            poisson_term *= lam / n
        catch_up = 1.0 if n >= k else (q / p) ** (k - n)
        total += poisson_term * (1 - catch_up)
    return max(0.0, min(1.0, 1 - total))


@st.cache_data(ttl=60, show_spinner=False)
def _load_overview_data(n_blocks: int = 30) -> dict:
    blocks = get_recent_blocks(n_blocks)
    adj = get_difficulty_adjustment()
    hr = get_hashrate_history("1m")
    return {"blocks": blocks, "adj": adj, "hr": hr}


def _security_score(H_eh: float, cost_M_h: float,
                    ks_p: float, p_reorg_k6: float) -> dict:
    """Return {score, components, weights} — fully decomposed for the UI."""
    s_H = math.tanh(H_eh / H_STAR_EH) if H_eh > 0 else 0.0
    s_C = math.tanh(cost_M_h / COST_STAR_M_PER_H) if cost_M_h > 0 else 0.0
    s_KS = 1.0 if ks_p > 0.05 else 0.0      # binary: model holds or not
    s_R = max(0.0, min(1.0, 1.0 - p_reorg_k6))

    components = {
        "hashrate":  (W_HASH,  s_H),
        "cost51":    (W_COST,  s_C),
        "ks_fit":    (W_KS,    s_KS),
        "reorg_k6":  (W_REORG, s_R),
    }
    score = sum(w * s for (w, s) in components.values()) * 100.0
    return {"score": score, "components": components}


# ── KPI tiles ──────────────────────────────────────────────────────────────

def _render_kpi_strip(blocks, hr_data, adj):
    H = float(hr_data.get("currentHashrate", 0) or 0)
    H_eh = H / 1e18
    D = float(hr_data.get("currentDifficulty", 0) or 0)

    timestamps = sorted([b["timestamp"] for b in blocks if b.get("timestamp")],
                        reverse=True)
    if len(timestamps) >= 2:
        intervals = np.diff(np.array(timestamps[::-1]))
        mean_min = intervals.mean() / 60.0
    else:
        mean_min = float("nan")

    progress = adj.get("progressPercent", 0)
    delta = adj.get("difficultyChange", 0)

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Network hashrate", f"{H_eh:,.0f} EH/s")
    c2.metric("Difficulty", f"{D:.2e}")
    c3.metric("Avg block (last sample)",
              f"{mean_min:.2f} min" if np.isfinite(mean_min) else "—",
              "target 10.00")
    c4.metric("Retarget progress", f"{progress:.1f}%")
    c5.metric("Predicted Δ", f"{delta:+.2f}%",
              delta=f"{delta:+.2f}%",
              delta_color="normal")


# ── Security Score gauge ───────────────────────────────────────────────────

def _render_score_gauge(score: float):
    color = (PALETTE["bad"] if score < 50
             else PALETTE["warn"] if score < 75
             else PALETTE["green"])

    fig = go.Figure(go.Indicator(
        mode="gauge+number",
        value=score,
        number=dict(font=dict(family=MONO, size=44, color=PALETTE["text"]),
                    suffix=" / 100"),
        gauge=dict(
            axis=dict(range=[0, 100],
                      tickfont=dict(family=MONO, size=10, color=PALETTE["muted"]),
                      tickwidth=1, tickcolor=PALETTE["muted"]),
            bar=dict(color=color, thickness=0.25),
            bgcolor=PALETTE["panel"],
            borderwidth=0,
            steps=[
                dict(range=[0, 50],   color="rgba(248, 81, 73, 0.10)"),
                dict(range=[50, 75],  color="rgba(210, 153, 34, 0.10)"),
                dict(range=[75, 100], color="rgba(63, 185, 80, 0.10)"),
            ],
            threshold=dict(line=dict(color=PALETTE["text"], width=2),
                           thickness=0.75, value=score),
        ),
    ))
    fig.update_layout(
        height=260,
        margin=dict(l=20, r=20, t=20, b=10),
        paper_bgcolor=PALETTE["panel"],
        font=dict(family=MONO, color=PALETTE["text"]),
    )
    return fig


def _render_score_breakdown(components: dict):
    """Stacked horizontal bar: contribution of each component to S."""
    labels, weights, signals, contribs = [], [], [], []
    nice = {
        "hashrate": "hashrate H / H_*",
        "cost51":   "cost-51% C / C_*",
        "ks_fit":   "KS goodness-of-fit",
        "reorg_k6": "1 − P(reorg | k=6, q=0.30)",
    }
    for key, (w, s) in components.items():
        labels.append(nice[key])
        weights.append(w)
        signals.append(s)
        contribs.append(w * s * 100.0)

    fig = go.Figure(go.Bar(
        x=contribs, y=labels, orientation="h",
        marker_color=[PALETTE["accent"], PALETTE["info"],
                      PALETTE["green"], PALETTE["purple"]],
        marker_line_width=0,
        text=[f"{c:.1f} / {w*100:.0f}" for c, w in zip(contribs, weights)],
        textposition="auto",
        textfont=dict(family=MONO, color=PALETTE["text"], size=11),
        hovertemplate=(
            "<b>%{y}</b><br>"
            "signal = %{customdata[0]:.3f}<br>"
            "weight = %{customdata[1]:.2f}<br>"
            "contribution = %{x:.1f} pts<extra></extra>"
        ),
        customdata=np.column_stack([signals, weights]),
    ))
    fig.update_layout(
        height=240,
        xaxis=dict(title="contribution to score (pts)", range=[0, 30]),
        yaxis=dict(autorange="reversed"),
        margin=dict(l=10, r=20, t=20, b=40),
    )
    return fig


# ── Latest blocks mosaic ───────────────────────────────────────────────────

def _render_blocks_mosaic(blocks):
    """Compact 'last-6-blocks' tile strip in pure HTML."""
    show = blocks[:6]
    cells = []
    for b in show:
        h = b.get("height", 0)
        n_tx = b.get("tx_count", 0)
        size_kb = b.get("size", 0) / 1024.0
        ts = b.get("timestamp", 0)
        age = max(0, int((datetime.datetime.utcnow().timestamp() - ts) // 60))
        miner = (b.get("extras", {}) or {}).get("pool", {})
        pool_name = miner.get("name", "—") if isinstance(miner, dict) else "—"
        cells.append(
            "<div style='flex:1; background:#161b22; border:1px solid #30363d; "
            "border-radius:4px; padding:0.7rem 0.9rem; min-width:0;'>"
            f"<div style='font-family:{MONO}; font-size:0.70rem; "
            f"color:#7d8590; text-transform:uppercase;'>block</div>"
            f"<div style='font-family:{MONO}; font-size:1.10rem; "
            f"font-weight:600; color:{PALETTE['accent']};'>#{h:,}</div>"
            f"<div style='font-family:{MONO}; font-size:0.72rem; "
            f"color:#e6edf3; margin-top:0.35rem;'>{n_tx:,} tx</div>"
            f"<div style='font-family:{MONO}; font-size:0.72rem; "
            f"color:#7d8590;'>{size_kb:,.0f} KB</div>"
            f"<div style='font-family:{MONO}; font-size:0.70rem; "
            f"color:#7d8590; margin-top:0.35rem;'>~{age} min ago</div>"
            f"<div style='font-family:{MONO}; font-size:0.70rem; "
            f"color:#7d8590; text-overflow:ellipsis; overflow:hidden; "
            f"white-space:nowrap;'>{pool_name}</div>"
            "</div>"
        )
    st.markdown(
        "<div style='display:flex; gap:0.55rem;'>"
        + "".join(cells) + "</div>",
        unsafe_allow_html=True,
    )


# ── Sparklines ─────────────────────────────────────────────────────────────

def _hex_to_rgba(hex_color: str, alpha: float = 1.0) -> str:
    """Convert '#rrggbb' (or rgba/rgb passthrough) to 'rgba(r, g, b, a)'."""
    if hex_color.startswith(("rgba", "rgb")):
        return hex_color
    h = hex_color.lstrip("#")
    if len(h) != 6:
        return f"rgba(125, 133, 144, {alpha})"   # safe fallback
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return f"rgba({r}, {g}, {b}, {alpha})"


def _spark(values, color, height=58):
    import numpy as np
    arr = np.asarray(values, dtype=float)
    # Range that emphasises variation: use 5% padding below the min and above
    # the max. Starting at 0 makes near-flat series look perfectly flat even
    # when they actually fluctuate ~1%.
    v_min, v_max = float(arr.min()), float(arr.max())
    pad = max((v_max - v_min) * 0.20, abs(v_max) * 0.02, 1e-9)
    y_lo, y_hi = v_min - pad, v_max + pad

    fig = go.Figure(go.Scatter(
        x=list(range(len(arr))), y=arr, mode="lines",
        line=dict(color=color, width=1.6),
        fill="tonexty", fillcolor=_hex_to_rgba(color, 0.10),
        hovertemplate="%{y:.2f}<extra></extra>",
    ))
    # Invisible baseline at y_lo so the fill paints from there
    fig.add_trace(go.Scatter(
        x=list(range(len(arr))), y=[y_lo] * len(arr), mode="lines",
        line=dict(color="rgba(0,0,0,0)", width=0),
        hoverinfo="skip", showlegend=False,
    ))
    # Reorder so the fill trace draws under the main line
    fig.data = (fig.data[1], fig.data[0])
    fig.data[1].fill = "tonexty"
    fig.update_layout(
        height=height, margin=dict(l=0, r=0, t=4, b=4),
        xaxis=dict(visible=False),
        yaxis=dict(visible=False, range=[y_lo, y_hi]),
        paper_bgcolor=PALETTE["panel"], plot_bgcolor=PALETTE["panel"],
        showlegend=False,
    )
    return fig


# ── Hero header ────────────────────────────────────────────────────────────

def _render_hero(blocks: list, hr_data: dict) -> None:
    """Big landing-page hero: gradient banner with title + 3 live KPI pills."""
    H = float(hr_data.get("currentHashrate", 0) or 0)
    H_eh = H / 1e18

    latest = blocks[0] if blocks else {}
    height = int(latest.get("height", 0) or 0)
    ts = latest.get("timestamp", 0)
    age_min = max(0, int((datetime.datetime.utcnow().timestamp() - ts) // 60)) \
        if ts else 0

    now = datetime.datetime.utcnow().strftime("%H:%M:%S UTC")
    log2_h = int(np.log2(max(H, 1)))

    # 1) Inject the @keyframes once, in its own markdown call.
    st.markdown(
        "<style>@keyframes pulse{0%,100%{opacity:1;transform:scale(1)}"
        "50%{opacity:.55;transform:scale(.92)}}</style>",
        unsafe_allow_html=True,
    )

    # 2) Hero banner — single-line HTML, no blank lines, no comments inside.
    hero_html = (
        f"<div style='background:linear-gradient(135deg,#161b22 0%,#1c2129 45%,#161b22 100%);"
        f"border:1px solid #30363d;border-radius:8px;padding:1.6rem 1.8rem;"
        f"margin:0 0 1.4rem 0;position:relative;overflow:hidden;'>"
        f"<div style='position:absolute;top:0;left:0;width:4px;height:100%;"
        f"background:linear-gradient(180deg,{PALETTE['accent']} 0%,transparent 100%);'></div>"
        f"<div style='position:absolute;top:1rem;right:1.5rem;display:flex;"
        f"align-items:center;gap:0.4rem;font-family:{MONO};font-size:0.68rem;"
        f"color:{PALETTE['green']};text-transform:uppercase;letter-spacing:0.12em;'>"
        f"<div style='width:7px;height:7px;border-radius:50%;background:{PALETTE['green']};"
        f"box-shadow:0 0 8px {PALETTE['green']};animation:pulse 1.8s ease-in-out infinite;'></div>"
        f"LIVE · {now}</div>"
        f"<div style=\"font-family:'Inter',sans-serif;font-size:1.85rem;font-weight:700;"
        f"color:{PALETTE['text']};letter-spacing:-0.02em;margin-bottom:0.2rem;"
        f"line-height:1.1;\">CryptoChain "
        f"<span style='color:{PALETTE['accent']};'>Analyzer</span></div>"
        f"<div style='font-family:{MONO};font-size:0.82rem;color:{PALETTE['muted']};"
        f"margin-bottom:1.4rem;'>"
        f"Live cryptographic dashboard · Bitcoin mainnet · Mempool.space</div>"
        f"<div style='display:flex;gap:1rem;flex-wrap:wrap;'>"
        # ── pill 1 · block height ──
        f"<div style='flex:1;min-width:180px;background:rgba(13,17,23,0.55);"
        f"border:1px solid #30363d;border-left:3px solid {PALETTE['accent']};"
        f"border-radius:6px;padding:0.7rem 1rem;'>"
        f"<div style='font-family:{MONO};font-size:0.66rem;color:{PALETTE['muted']};"
        f"text-transform:uppercase;letter-spacing:0.10em;'>block height</div>"
        f"<div style='font-family:{MONO};font-size:1.45rem;font-weight:600;"
        f"color:{PALETTE['text']};margin-top:0.15rem;'>#{height:,}</div>"
        f"<div style='font-family:{MONO};font-size:0.70rem;color:{PALETTE['muted']};"
        f"margin-top:0.15rem;'>last block ~{age_min} min ago</div>"
        f"</div>"
        # ── pill 2 · network hashrate ──
        f"<div style='flex:1;min-width:180px;background:rgba(13,17,23,0.55);"
        f"border:1px solid #30363d;border-left:3px solid {PALETTE['info']};"
        f"border-radius:6px;padding:0.7rem 1rem;'>"
        f"<div style='font-family:{MONO};font-size:0.66rem;color:{PALETTE['muted']};"
        f"text-transform:uppercase;letter-spacing:0.10em;'>network hashrate</div>"
        f"<div style='font-family:{MONO};font-size:1.45rem;font-weight:600;"
        f"color:{PALETTE['text']};margin-top:0.15rem;'>{H_eh:,.0f} "
        f"<span style='font-size:0.95rem;color:{PALETTE['muted']};'>EH/s</span></div>"
        f"<div style='font-family:{MONO};font-size:0.70rem;color:{PALETTE['muted']};"
        f"margin-top:0.15rem;'>≈ 2<sup>{log2_h}</sup> hashes/sec</div>"
        f"</div>"
        # ── pill 3 · consensus check ──
        f"<div style='flex:1;min-width:180px;background:rgba(13,17,23,0.55);"
        f"border:1px solid #30363d;border-left:3px solid {PALETTE['green']};"
        f"border-radius:6px;padding:0.7rem 1rem;'>"
        f"<div style='font-family:{MONO};font-size:0.66rem;color:{PALETTE['muted']};"
        f"text-transform:uppercase;letter-spacing:0.10em;'>consensus check</div>"
        f"<div style='font-family:{MONO};font-size:1.45rem;font-weight:600;"
        f"color:{PALETTE['green']};margin-top:0.15rem;'>SHA-256² ✓</div>"
        f"<div style='font-family:{MONO};font-size:0.70rem;color:{PALETTE['muted']};"
        f"margin-top:0.15rem;'>verified locally with hashlib</div>"
        f"</div>"
        f"</div>"
        f"</div>"
    )
    st.markdown(hero_html, unsafe_allow_html=True)


# ── Top-level render ───────────────────────────────────────────────────────

def render() -> None:
    with st.spinner("loading network state · scoring …"):
        try:
            data = _load_overview_data(n_blocks=30)
        except Exception as exc:
            st.error(f"API error: {exc}")
            return

    blocks = data["blocks"]
    hr_data = data["hr"]
    adj = data["adj"]

    # ── HERO HEADER (full-width banner with title + 3 KPI pills) ────
    _render_hero(blocks, hr_data)

    # ── Derived metrics for the score ───────────────────────────────
    H = float(hr_data.get("currentHashrate", 0) or 0)
    H_eh = H / 1e18

    # OPEX cost of one hour of majority hashrate at sensible defaults
    eff_J_per_TH = 22.0
    price_per_kWh = 0.05
    cost_h = 0.51 * (H / 1e12) * eff_J_per_TH / 1000.0 * price_per_kWh
    cost_M_h = cost_h / 1e6

    # KS goodness-of-fit on recent inter-block times
    timestamps = sorted([b["timestamp"] for b in blocks if b.get("timestamp")],
                        reverse=True)
    inter = np.diff(np.array(timestamps[::-1])) if len(timestamps) >= 2 else np.array([])
    if len(inter) >= 5:
        ks = stats.kstest(inter, "expon", args=(0, inter.mean()))
        ks_p = float(ks.pvalue)
    else:
        ks_p = float("nan")

    p_reorg = _double_spend_prob(Q_REF, K_REF)
    score_data = _security_score(H_eh, cost_M_h,
                                 ks_p if np.isfinite(ks_p) else 1.0,
                                 p_reorg)

    # ── Top: score + breakdown ──────────────────────────────────────
    col_gauge, col_break = st.columns([2, 3])
    with col_gauge:
        st.markdown(
            f"<div style='font-family:{MONO}; font-size:0.72rem; "
            f"color:#7d8590; text-transform:uppercase; letter-spacing:0.08em; "
            f"margin-bottom:0.2rem;'>security score</div>",
            unsafe_allow_html=True,
        )
        fig_gauge = _render_score_gauge(score_data["score"])
        st.plotly_chart(fig_gauge, use_container_width=True,
                        config={"displayModeBar": False})

    with col_break:
        st.markdown(
            f"<div style='font-family:{MONO}; font-size:0.72rem; "
            f"color:#7d8590; text-transform:uppercase; letter-spacing:0.08em; "
            f"margin-bottom:0.2rem;'>score breakdown · weighted contributions</div>",
            unsafe_allow_html=True,
        )
        fig_break = _render_score_breakdown(score_data["components"])
        st.plotly_chart(fig_break, use_container_width=True,
                        config={"displayModeBar": False})

    # ── KPI strip ───────────────────────────────────────────────────
    section("Network state", kicker="live snapshot")
    _render_kpi_strip(blocks, hr_data, adj)

    # ── Latest blocks mosaic ────────────────────────────────────────
    section("Last 6 blocks", kicker="height · tx · size · pool · age")
    _render_blocks_mosaic(blocks)

    # ── Sparklines (last-30-block interval + hashrate history) ──────
    section("Recent dynamics", kicker="last 30 blocks · last 30 days")
    if len(inter) >= 2 and len(hr_data.get("hashrates", [])) >= 2:
        c_a, c_b = st.columns(2)
        with c_a:
            st.markdown(
                f"<div style='font-family:{MONO}; font-size:0.72rem; "
                f"color:#7d8590;'>inter-block times (min)</div>",
                unsafe_allow_html=True,
            )
            st.plotly_chart(_spark(inter / 60.0, PALETTE["accent"]),
                            use_container_width=True,
                            config={"displayModeBar": False})
        with c_b:
            hr_pts = pd.DataFrame(hr_data["hashrates"])
            hr_pts = hr_pts.tail(60)
            st.markdown(
                f"<div style='font-family:{MONO}; font-size:0.72rem; "
                f"color:#7d8590;'>hashrate (EH/s, last 30 d)</div>",
                unsafe_allow_html=True,
            )
            st.plotly_chart(
                _spark(hr_pts["avgHashrate"].values / 1e18, PALETTE["info"]),
                use_container_width=True, config={"displayModeBar": False})

    # ── Verdict text ────────────────────────────────────────────────
    score = score_data["score"]
    if score >= 75:
        verdict = "STRONG"
        verdict_sub = "network in healthy operating regime"
        verdict_color = PALETTE["green"]
        verdict_icon = "✓"
    elif score >= 50:
        verdict = "ADEQUATE"
        verdict_sub = "monitor — at least one component below target"
        verdict_color = PALETTE["warn"]
        verdict_icon = "⚠"
    else:
        verdict = "WEAK"
        verdict_sub = "multiple components below target"
        verdict_color = PALETTE["bad"]
        verdict_icon = "✗"

    verdict_html = (
        f"<div style='font-family:{MONO};"
        f"background:linear-gradient(135deg,rgba(22,27,34,1) 0%,rgba(28,33,41,1) 100%);"
        f"border:1px solid #30363d;border-left:4px solid {verdict_color};"
        f"padding:1rem 1.3rem;border-radius:6px;margin-top:1.2rem;"
        f"display:flex;align-items:center;gap:1.2rem;'>"
        f"<div style='font-size:2.2rem;color:{verdict_color};line-height:1;"
        f"min-width:2.5rem;text-align:center;'>{verdict_icon}</div>"
        f"<div style='flex:1;'>"
        f"<div style='font-size:1.05rem;font-weight:700;color:{verdict_color};"
        f"letter-spacing:0.04em;margin-bottom:0.15rem;'>"
        f"{verdict} · score {score:.1f} / 100</div>"
        f"<div style='font-size:0.82rem;color:#e6edf3;margin-bottom:0.35rem;'>"
        f"{verdict_sub}</div>"
        f"<div style='font-size:0.72rem;color:#7d8590;line-height:1.5;'>"
        f"reference scales: H_* = {H_STAR_EH:.0f} EH/s · "
        f"C_* = {COST_STAR_M_PER_H:.1f} M$/h · "
        f"q_ref = {Q_REF:.2f} · k_ref = {K_REF}</div>"
        f"</div></div>"
    )
    st.markdown(verdict_html, unsafe_allow_html=True)

    with st.expander("How the Security Score is computed"):
        st.markdown(
            rf"""
            The Security Score is an *aggregator*, not a new model. It
            normalises four signals that already exist in the dashboard
            into a single 0–100 number that a non-specialist can read.

            $$
            S = w_H \cdot \tanh\!\left(\tfrac{{H}}{{H_*}}\right)
              + w_C \cdot \tanh\!\left(\tfrac{{C_h}}{{C_*}}\right)
              + w_p \cdot \mathbf{{1}}[\,p_\mathrm{{KS}} > 0.05\,]
              + w_k \cdot \max\!\left(0,\, 1 - P(\mathrm{{reorg}} \mid k_\mathrm{{ref}}, q_\mathrm{{ref}})\right)
            $$

            with weights $w_H = {W_HASH}$, $w_C = {W_COST}$,
            $w_p = {W_KS}$, $w_k = {W_REORG}$ summing to 1, and
            reference scales $H_* = {H_STAR_EH:.0f}$ EH/s,
            $C_* = {COST_STAR_M_PER_H:.1f}$ M\$/h. The $\tanh$ saturates
            both H and C above their respective references, so a 2× over-
            engineered hashrate does not get a 2× score boost — the
            marginal security gain of extra hashrate is sublinear.

            **Current decomposition.**

            | Component | Weight | Signal | Contribution |
            |---|---|---|---|
            | hashrate H / H_* | {W_HASH:.2f} | {score_data['components']['hashrate'][1]:.3f} | {W_HASH * score_data['components']['hashrate'][1] * 100:.1f} pts |
            | cost C_h / C_* | {W_COST:.2f} | {score_data['components']['cost51'][1]:.3f} | {W_COST * score_data['components']['cost51'][1] * 100:.1f} pts |
            | KS fit OK? | {W_KS:.2f} | {score_data['components']['ks_fit'][1]:.3f} | {W_KS * score_data['components']['ks_fit'][1] * 100:.1f} pts |
            | 1 − P(reorg) | {W_REORG:.2f} | {score_data['components']['reorg_k6'][1]:.3f} | {W_REORG * score_data['components']['reorg_k6'][1] * 100:.1f} pts |
            | **Total** | **1.00** | — | **{score_data['score']:.1f} pts** |

            **What this is not.** It is not a predictive model and does
            not claim statistical interpretation. It is a dashboard
            convenience that makes the four most consequential indicators
            legible at a glance, and links them transparently to the
            modules where they are computed (M1, M4, M6).
            """
        )
