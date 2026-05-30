"""
M6 · Security Score · 51%-Attack Economics

A live engineering view of how secure the *current* Bitcoin chain is
against a malicious miner with a fraction *q* of total hashrate.

Two complementary models are shown.

Model A · Cost of one hour of majority hashrate
-----------------------------------------------
A back-of-the-envelope OPEX bound for renting/operating enough mining
power to outpace the honest network. Inputs:

    H        live network hashrate  (mempool.space)
    P        electricity price      (USD / kWh, user-tunable)
    eff      modern ASIC efficiency (J / TH, user-tunable; e.g.
             Antminer S21: ~17.5 J/TH, S19 XP: ~22 J/TH)

Then attacker hashrate q·H sustained one hour costs

    cost(q, h)  =  q · H · 3600 · eff · P
                 =  q · H[TH/s] · 3600 · eff[J/TH] / 3.6e6 · P[$/kWh]    [USD]

This is a *floor*; real attackers also pay capital, opportunity (lost
honest reward) and bandwidth costs.

Model B · Probability of double-spend after k confirmations
-----------------------------------------------------------
Nakamoto 2008, §11. Let q be the attacker's hashrate share. The
attacker's chain advances Δ blocks behind the honest one; the
probability that they ever catch up from z blocks behind is

    P(catch up | z) = (q / (1 − q))^z       if q < 0.5
                    = 1                     if q ≥ 0.5

After k honest confirmations the attacker's chain length follows
Poisson(λ = k · q / (1 − q)), and the probability of a successful
double-spend simplifies to

    P(success | k) = 1 − Σ_{n=0..k}  Po(n; λ) · (1 − (q/(1−q))^(k−n))

We tabulate this for k = 1..12 and q ∈ {0.10, 0.20, 0.30, 0.40, 0.45}.

References
----------
    Nakamoto 2008, §11 (Calculations)
    Rosenfeld 2014 — Analysis of hashrate-based double spending
    Cambridge CCAF — global Bitcoin electricity & efficiency surveys
"""

import math

import numpy as np
import plotly.graph_objects as go
import streamlit as st

from api.blockchain_client import get_hashrate_history
from api.ui import MONO, PALETTE, section

# ── Nakamoto §11 — closed-form double-spend probability ───────────────────

def double_spend_prob(q: float, k: int) -> float:
    """Probability of a successful double-spend after k confirmations,
    given attacker hashrate share q. Algorithm: Nakamoto 2008 §11.
    """
    if q <= 0:
        return 0.0
    if q >= 0.5:
        return 1.0
    p = 1 - q
    lam = k * q / p
    total = 0.0
    poisson_term = math.exp(-lam)  # P(n=0)
    for n in range(k + 1):
        if n > 0:
            poisson_term *= lam / n
        catch_up = 1.0 if n >= k else (q / p) ** (k - n)
        total += poisson_term * (1 - catch_up)
    return max(0.0, min(1.0, 1 - total))


# ── Render ─────────────────────────────────────────────────────────────────

def render() -> None:
    from api.ui import module_hero
    module_hero(
        "M6", "51% Attack Security Score",
        "Model A · electricity OPEX floor · Model B · Nakamoto §11 closed form",
        PALETTE["bad"],
    )
    section("Security score · 51%-attack economics & Nakamoto §11",
            kicker="m6 · security score (optional)")

    st.markdown(
        f"<div style='font-family:{MONO}; font-size:0.82rem; color:#7d8590; "
        f"line-height:1.6;'>"
        f"two-model security view: <span style='color:#e6edf3;'>(A)</span> "
        f"OPEX cost of renting majority hashrate for one hour, and "
        f"<span style='color:#e6edf3;'>(B)</span> probability that an "
        f"attacker with share <code>q</code> reverses a transaction "
        f"with <code>k</code> confirmations."
        f"</div>",
        unsafe_allow_html=True,
    )

    # ── Inputs ─────────────────────────────────────────────────────────
    col_a, col_b, col_c = st.columns(3)
    with col_a:
        electricity = st.number_input(
            "Electricity (USD / kWh)",
            min_value=0.01, max_value=0.50, value=0.05, step=0.005,
            format="%.3f", key="m6_kwh",
        )
        st.caption("global mining-fleet weighted average ≈ $0.045–0.06")
    with col_b:
        efficiency = st.number_input(
            "Fleet efficiency (J / TH)",
            min_value=15.0, max_value=80.0, value=22.0, step=0.5,
            format="%.1f", key="m6_eff",
        )
        st.caption("S19j Pro 29.5 · S19 XP 22 · S21 17.5 · S21 XP 13.5")
    with col_c:
        if st.button("↻ refresh", key="m6_refresh"):
            st.cache_data.clear()
            st.rerun()

    # ── Hashrate (re-use M3 cache) ─────────────────────────────────────
    try:
        hr_data = get_hashrate_history("3m")
    except Exception as exc:
        st.error(f"API error: {exc}")
        return

    H = hr_data.get("currentHashrate", 0) or 0  # H/s
    H_TH = H / 1e12                              # TH/s

    # Attacker share slider
    q = st.slider("Attacker hashrate share  q",
                  0.05, 0.49, 0.30, step=0.01, key="m6_q",
                  format="%.2f")

    # ── Cost model ─────────────────────────────────────────────────────
    section("Model A · OPEX of one hour of majority hashrate",
            kicker="electricity-only floor")

    # Cost per hour for q · H
    # power [W] = q·H[TH/s] · eff[J/TH]
    # energy [kWh / hour] = power [kW]
    power_kW = q * H_TH * efficiency / 1000.0
    cost_hour = power_kW * electricity

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Network hashrate  H", f"{H / 1e18:.1f} EH/s")
    c2.metric("Attacker H  ·  q·H", f"{q * H / 1e18:.1f} EH/s")
    c3.metric("Power draw", f"{power_kW / 1e6:.2f} GW")
    c4.metric("Cost / hour (50%+1)",
              f"${cost_hour / 1e6:,.2f} M",
              delta=f"~ ${cost_hour * 24 / 1e6:,.1f} M / day")

    # Cost-vs-q curve at fixed H, eff, P
    qs = np.linspace(0.51, 1.00, 50)  # majority attacks
    costs = qs * H_TH * efficiency / 1000.0 * electricity / 1e6  # $M / h

    fig_cost = go.Figure()
    fig_cost.add_trace(go.Scatter(
        x=qs, y=costs, mode="lines",
        line=dict(color=PALETTE["accent"], width=2),
        fill="tozeroy", fillcolor="rgba(247,147,26,0.10)",
        hovertemplate="q = %{x:.2f}<br>$ %{y:.2f} M / hour<extra></extra>",
        name="cost (electricity only)",
    ))
    # Mark the conventional 51% threshold (the *only* point relevant to
    # this curve, which is itself the majority-attack regime).
    fig_cost.add_vline(
        x=0.51, line_dash="dash",
        line_color=PALETTE["info"], line_width=1,
        annotation_text="51% threshold", annotation_position="top",
        annotation_font=dict(family=MONO, size=10, color=PALETTE["info"]),
    )
    fig_cost.update_layout(
        height=300,
        xaxis_title="attacker hashrate share  q",
        yaxis_title="cost / hour (USD millions)",
        title="Electricity-only OPEX floor of a 51% attack",
    )
    st.plotly_chart(fig_cost, use_container_width=True,
                    config={"displayModeBar": False})

    st.markdown(
        f"<div style='font-family:{MONO}; font-size:0.78rem; color:#7d8590; "
        f"line-height:1.6;'>"
        f"this is a <span style='color:#e6edf3;'>floor</span>: real attackers "
        f"also pay capex amortisation, foregone block reward, hosting and "
        f"bandwidth. CCAF estimates a fully-burdened figure ~3–5× higher."
        f"</div>",
        unsafe_allow_html=True,
    )

    # ── Nakamoto §11 ───────────────────────────────────────────────────
    section("Model B · double-spend probability",
            kicker="Nakamoto 2008 · §11")

    qs_grid = [0.10, 0.20, 0.30, 0.40, 0.45, 0.49]
    ks = list(range(1, 25))
    fig_p = go.Figure()

    palette_lines = [PALETTE["green"], PALETTE["info"],
                     PALETTE["purple"], PALETTE["orange"],
                     PALETTE["bad"], "#ff7b72"]
    for q_i, color in zip(qs_grid, palette_lines):
        ys = [double_spend_prob(q_i, k) for k in ks]
        fig_p.add_trace(go.Scatter(
            x=ks, y=ys, mode="lines+markers",
            line=dict(color=color, width=1.6),
            marker=dict(size=4),
            name=f"q = {q_i:.2f}",
            hovertemplate="k = %{x}<br>P = %{y:.4g}<extra></extra>",
        ))

    fig_p.update_layout(
        height=400,
        xaxis_title="confirmations  k",
        yaxis_title="P(successful double-spend)",
        yaxis_type="log",
        yaxis_range=[-12, 0],
        legend=dict(
            orientation="h",
            x=0.5, xanchor="center",
            y=1.10, yanchor="bottom",
            bgcolor="rgba(0,0,0,0)",
            font=dict(family=MONO, size=10),
        ),
        margin=dict(l=60, r=20, t=70, b=50),
        title="P(reorg ≥ k blocks)  vs  k  (log scale)",
    )
    st.plotly_chart(fig_p, use_container_width=True,
                    config={"displayModeBar": False})

    # Confirmations table for the chosen q
    section(f"Confirmations table · q = {q:.2f}",
            kicker="Nakamoto §11 closed form")
    rows = []
    for k in [1, 2, 3, 6, 10, 12, 24, 48, 100, 144]:
        p = double_spend_prob(q, k)
        rows.append({
            "k (confirmations)": k,
            "P(success)":        f"{p:.4g}",
            "−log₁₀ P":          (f"{-math.log10(p):.2f}"
                                  if p > 1e-300 else ">300"),
            "minutes (≈)":       f"{k * 10:.0f}",
        })

    st.markdown(
        "<table style='font-family:" + MONO + "; font-size:0.82rem; "
        "width:100%; border-collapse:collapse; color:#e6edf3;'>"
        "<thead><tr style='border-bottom:1px solid #30363d;'>"
        "<th style='text-align:right; padding:0.4rem 0.7rem; color:#7d8590; "
        "font-weight:500;'>k (confirmations)</th>"
        "<th style='text-align:right; padding:0.4rem 0.7rem; color:#7d8590; "
        "font-weight:500;'>P(success)</th>"
        "<th style='text-align:right; padding:0.4rem 0.7rem; color:#7d8590; "
        "font-weight:500;'>−log₁₀ P</th>"
        "<th style='text-align:right; padding:0.4rem 0.7rem; color:#7d8590; "
        "font-weight:500;'>≈ minutes</th></tr></thead><tbody>" +
        "".join(
            "<tr style='border-bottom:1px solid #21262d;'>"
            f"<td style='text-align:right; padding:0.4rem 0.7rem; "
            f"color:#f7931a;'>{r['k (confirmations)']}</td>"
            f"<td style='text-align:right; padding:0.4rem 0.7rem;'>{r['P(success)']}</td>"
            f"<td style='text-align:right; padding:0.4rem 0.7rem;'>{r['−log₁₀ P']}</td>"
            f"<td style='text-align:right; padding:0.4rem 0.7rem; "
            f"color:#7d8590;'>{r['minutes (≈)']}</td>"
            "</tr>" for r in rows
        ) +
        "</tbody></table>",
        unsafe_allow_html=True,
    )

    with st.expander("Theory · how to read both models together"):
        st.markdown(
            """
            **Cost is necessary but not sufficient.** Model A says
            renting `q·H` for an hour costs *X*. To monetise that hour,
            the attacker must also (i) build a fork in secret while
            paying the cost, (ii) pull off a double-spend bigger than
            the cost, and (iii) escape liquidation — which is why most
            historical 51% attacks have happened on small chains
            (BTG 2018, ETC 2019, 2020) where Model A's *X* is < $10k/h.

            **Model B is what wallets really care about.**
            Coinbase, Kraken et al. set per-asset confirmation policies
            from this exact formula. Bitcoin's typical k = 6 puts the
            attacker at q = 0.10 below 10⁻⁴; at q = 0.30 they need
            **k ≈ 24** to hit the same floor.

            **Rule of thumb.** For *q* < 0.5,
            P ≈ exp(−2k(0.5 − q)²) for moderate k, so doubling
            confirmations roughly squares the success probability.
            That is the underlying reason Bitcoin's "irreversibility"
            scales **exponentially** with confirmations — and why the
            yellow line (q = 0.45) flattens out so close to 1: when
            you are nearly at parity with the honest chain, no realistic
            number of confirmations is enough.
            """
        )
