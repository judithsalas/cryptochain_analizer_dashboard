"""
M1 · Proof of Work Monitor

Live engineering view of Bitcoin's mining state.

Cryptographic metrics displayed:

    1. Difficulty D and target T = T_max / D (Topic 7 §6).
       The block header field `bits` encodes T in compact form;
       miners must find a nonce such that SHA256²(header) < T.

    2. Equivalent leading zero bits = 256 − ⌈log₂(T)⌉.
       Direct visual proof of work — every leading zero of the block
       hash is one bit of computational evidence.

    3. Hashrate H ≈ D · 2³² / 600  hashes/second.
       Inverted from the block-time equation; only an estimator.

    4. Inter-block time distribution.
       PoW is a Poisson process: hash attempts are i.i.d. Bernoulli
       trials with tiny success probability ⇒ inter-arrival times are
       Exp(λ). We test that hypothesis via Kolmogorov–Smirnov.

References:
    Nakamoto 2008, §3, §11
    BIP 9 / Bitcoin Core consensus.h (powLimit, target encoding)
"""

import datetime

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

# ── Cryptographic helpers ──────────────────────────────────────────────────

def bits_to_target_int(bits: int) -> int:
    """Decode the 4-byte compact encoding of `bits` to a 256-bit integer.

    target = mantissa · 256^(exponent − 3)   (Bitcoin Core style)
    """
    exponent = bits >> 24
    mantissa = bits & 0x007FFFFF
    return mantissa * (256 ** (exponent - 3))


def target_to_leading_zero_bits(target_int: int) -> int:
    """Number of leading zero bits in a 256-bit target threshold."""
    if target_int <= 0:
        return 256
    return 256 - target_int.bit_length()


def count_leading_zero_bits(hex_hash: str) -> int:
    value = int(hex_hash, 16)
    if value == 0:
        return 256
    return 255 - value.bit_length()


# ── Data loading ───────────────────────────────────────────────────────────

@st.cache_data(ttl=60, show_spinner=False)
def _load_m1_data(n_blocks: int) -> tuple:
    blocks = get_recent_blocks(n_blocks)
    adj = get_difficulty_adjustment()
    hr = get_hashrate_history("3m")
    return blocks, adj, hr


# ── Render ─────────────────────────────────────────────────────────────────

def render() -> None:
    from api.ui import PALETTE, module_hero
    module_hero(
        "M1", "Proof of Work Monitor",
        "bits → target · live difficulty · KS · 3D nonce hunt · hash lottery",
        PALETTE["accent"],
    )
    section("Proof of Work · current network state",
            kicker="m1 · pow monitor")

    col_slider, col_btn = st.columns([5, 1])
    with col_slider:
        n_blocks = st.slider("Sample size · blocks to analyse",
                             20, 200, 100, key="m1_n")
    with col_btn:
        st.write("")
        if st.button("↻ refresh", key="m1_refresh"):
            st.cache_data.clear()
            st.rerun()

    with st.spinner("loading live blocks · target · hashrate …"):
        try:
            blocks, adj, hr_data = _load_m1_data(n_blocks)
        except Exception as exc:
            st.error(f"API error: {exc}")
            return

    latest = blocks[0]
    difficulty = float(latest.get("difficulty", 0))
    bits = int(latest.get("bits", 0))
    block_hash = latest.get("id", "")

    target_int = bits_to_target_int(bits) if bits else 0
    target_hex = f"{target_int:064x}" if target_int else "—"
    required_zero_bits = target_to_leading_zero_bits(target_int) if target_int else 0
    actual_zero_bits = count_leading_zero_bits(block_hash) if block_hash else 0

    # Hash rate from difficulty: H = D · 2^32 / 600
    estimated_hr = difficulty * (2 ** 32) / 600 if difficulty else 0
    api_hr = hr_data.get("currentHashrate", 0) or 0

    # ── Top KPI strip ──────────────────────────────────────────────────
    section("Network state", kicker="kpis")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Block height", f"{latest.get('height', 0):,}")
    c2.metric("Difficulty (D)", f"{difficulty:,.2e}")
    c3.metric("Target zeros required", f"{required_zero_bits} bits")
    c4.metric("Hashrate (mempool)", f"{api_hr / 1e18:,.1f} EH/s")

    # ── Target threshold visualised in bits ────────────────────────────
    section("256-bit target threshold", kicker="bits → target")

    max_target = 0xFFFF * (256 ** (0x1d - 3))  # difficulty 1 target
    log_max = np.log2(float(max_target)) if max_target else 256
    log_target = np.log2(float(target_int)) if target_int else 0
    bits_difficulty = log_max - log_target

    st.markdown(
        f"<div style='font-family:{MONO}; font-size:0.82rem; color:#7d8590;'>"
        f"<span style='color:#e6edf3;'>bits</span> = "
        f"<code>0x{bits:08x}</code> &nbsp;·&nbsp; "
        f"exponent = <code>{bits >> 24}</code>, "
        f"mantissa = <code>0x{bits & 0x007FFFFF:06x}</code> &nbsp;·&nbsp; "
        f"work / hash ≈ <code>2^{bits_difficulty:.1f}</code>"
        f"</div>",
        unsafe_allow_html=True,
    )

    # Bit-bar: 256 squares, the first `required_zero_bits` are filled (zeros).
    n_total = 256
    fig_bits = go.Figure()
    xs = list(range(n_total))
    colors = ["#21262d"] * n_total
    for i in range(min(required_zero_bits, n_total)):
        colors[i] = PALETTE["accent"]
    fig_bits.add_trace(go.Bar(
        x=xs, y=[1] * n_total,
        marker_color=colors, marker_line_width=0,
        hovertemplate="bit %{x}<extra></extra>",
        showlegend=False,
    ))
    fig_bits.update_layout(
        height=70,
        margin=dict(l=10, r=10, t=10, b=10),
        xaxis=dict(showticklabels=False, showgrid=False, zeroline=False,
                   range=[-1, 256]),
        yaxis=dict(showticklabels=False, showgrid=False, zeroline=False,
                   range=[0, 1]),
        bargap=0.05,
        plot_bgcolor=PALETTE["panel"], paper_bgcolor=PALETTE["panel"],
    )
    st.plotly_chart(fig_bits, use_container_width=True,
                    config={"displayModeBar": False})

    st.markdown(
        f"<div style='font-family:{MONO}; font-size:0.74rem; color:#7d8590; "
        f"text-align:center; margin-top:-0.3rem;'>"
        f"<span style='color:{PALETTE['accent']};'>● {required_zero_bits} bits</span> "
        f"must be zero (≈ work factor 2^{required_zero_bits}) &nbsp;·&nbsp; "
        f"<span style='color:#21262d;'>●</span> remaining {256 - required_zero_bits} "
        f"unconstrained bits"
        f"</div>",
        unsafe_allow_html=True,
    )

    st.markdown(
        f"<div style='font-family:{MONO}; font-size:0.78rem; color:#7d8590; "
        f"margin-top:0.6rem; margin-bottom:0.2rem;'>target T (any valid hash &lt; T)</div>",
        unsafe_allow_html=True,
    )
    st.code(target_hex, language=None)
    st.markdown(
        f"<div style='font-family:{MONO}; font-size:0.78rem; color:#7d8590; "
        f"margin-top:0.4rem; margin-bottom:0.2rem;'>last accepted hash "
        f"({actual_zero_bits} leading zero bits)</div>",
        unsafe_allow_html=True,
    )
    st.code(block_hash, language=None)

    # ── Retargeting status ─────────────────────────────────────────────
    section("Next retarget", kicker="2,016-block period")
    c1, c2, c3, c4 = st.columns(4)
    progress = adj.get("progressPercent", 0)
    delta = adj.get("difficultyChange", 0)
    rem = adj.get("remainingBlocks", 0)
    eta_sec = adj.get("remainingTime", 0) / 1000  # mempool returns ms
    eta_dt = datetime.datetime.utcnow() + datetime.timedelta(seconds=eta_sec)
    c1.metric("Period progress", f"{progress:.1f}%")
    c2.metric("Blocks remaining", f"{rem:,}")
    c3.metric("Predicted Δ", f"{delta:+.2f}%",
              delta=f"{delta:+.2f}%", delta_color="normal")
    c4.metric("ETA", eta_dt.strftime("%Y-%m-%d %H:%M"))

    # ── Hashrate timeline ─────────────────────────────────────────────
    section("Estimated hashrate", kicker="last 90 days")
    hr_list = hr_data.get("hashrates", [])
    if hr_list:
        df_hr = pd.DataFrame(hr_list)
        df_hr["timestamp"] = pd.to_datetime(df_hr["timestamp"], unit="s")
        df_hr["EH"] = df_hr["avgHashrate"] / 1e18

        fig_hr = go.Figure()
        fig_hr.add_trace(go.Scatter(
            x=df_hr["timestamp"], y=df_hr["EH"],
            mode="lines", line=dict(color=PALETTE["accent"], width=1.6),
            fill="tozeroy", fillcolor="rgba(247,147,26,0.10)",
            hovertemplate="%{x|%Y-%m-%d}<br>%{y:.2f} EH/s<extra></extra>",
            name="Hashrate",
        ))
        fig_hr.update_layout(
            height=240,
            yaxis_title="EH/s",
            xaxis_title=None,
            showlegend=False,
        )
        st.plotly_chart(fig_hr, use_container_width=True,
                        config={"displayModeBar": False})

    # ── Inter-block times + KS test ───────────────────────────────────
    section("Inter-block times · Exponential goodness-of-fit",
            kicker=f"sample n = {n_blocks}")

    timestamps = sorted([b.get("timestamp") for b in blocks if b.get("timestamp")],
                        reverse=True)
    inter_s = np.array([timestamps[i] - timestamps[i + 1]
                        for i in range(len(timestamps) - 1)])
    inter_min = inter_s / 60.0
    mean_min = inter_min.mean() if len(inter_min) else 0

    # KS test against Exp(scale=mean) — fit-then-test (loose).
    if len(inter_s) >= 5:
        ks = stats.kstest(inter_s, "expon", args=(0, inter_s.mean()))
        ks_D, ks_p = ks.statistic, ks.pvalue
    else:
        ks_D, ks_p = float("nan"), float("nan")

    # CV: an Exp(λ) distribution has coefficient of variation = 1.
    cv = inter_min.std(ddof=1) / mean_min if mean_min else float("nan")

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Mean (μ̂)", f"{mean_min:.2f} min", "target: 10.00")
    c2.metric("CV ≈ σ/μ", f"{cv:.3f}", "Exp(λ) → 1.000")
    c3.metric("KS statistic D", f"{ks_D:.3f}")
    c4.metric("KS p-value", f"{ks_p:.3f}",
              delta=("cannot reject Exp" if ks_p > 0.05 else "reject Exp"),
              delta_color=("normal" if ks_p > 0.05 else "inverse"))

    # Histogram + theoretical PDF
    x_grid = np.linspace(0, max(inter_min) * 1.05, 300) if len(inter_min) else np.array([])
    pdf_theory = stats.expon(scale=mean_min).pdf(x_grid) if mean_min else np.array([])

    fig_hist = go.Figure()
    fig_hist.add_trace(go.Histogram(
        x=inter_min, nbinsx=24, histnorm="probability density",
        marker_color=PALETTE["accent"], opacity=0.75,
        marker_line_width=0,
        name="observed",
        hovertemplate="bin: %{x:.1f} min<br>density: %{y:.4f}<extra></extra>",
    ))
    fig_hist.add_trace(go.Scatter(
        x=x_grid, y=pdf_theory, mode="lines",
        line=dict(color=PALETTE["info"], width=2, dash="dash"),
        name=f"Exp(μ={mean_min:.1f})",
    ))
    fig_hist.update_layout(
        height=300,
        xaxis_title="inter-block time (min)",
        yaxis_title="density",
        legend=dict(x=0.7, y=0.9, bgcolor="rgba(13,17,23,0.6)"),
    )

    # Q-Q plot vs Exponential
    sample_sorted = np.sort(inter_min)
    n = len(sample_sorted)
    if n > 0 and mean_min > 0:
        q_theoretical = stats.expon(scale=mean_min).ppf(
            (np.arange(1, n + 1) - 0.5) / n
        )
    else:
        q_theoretical = np.array([])

    fig_qq = go.Figure()
    fig_qq.add_trace(go.Scatter(
        x=q_theoretical, y=sample_sorted,
        mode="markers",
        marker=dict(color=PALETTE["accent"], size=6,
                    line=dict(width=0)),
        name="observed",
        hovertemplate="theory: %{x:.1f}<br>obs: %{y:.1f}<extra></extra>",
    ))
    if len(q_theoretical):
        # Diagonal of reference: clamp to the common range so it doesn't
        # force either axis to stretch.
        m_ref = min(q_theoretical.max(), sample_sorted.max())
        fig_qq.add_trace(go.Scatter(
            x=[0, m_ref], y=[0, m_ref], mode="lines",
            line=dict(color=PALETTE["muted"], width=1, dash="dash"),
            name="y = x", hoverinfo="skip", showlegend=False,
        ))
    m_range_qq = float(min(q_theoretical.max(), sample_sorted.max())) * 1.10 \
        if len(q_theoretical) else 1.0
    fig_qq.update_layout(
        height=300,
        xaxis_title="theoretical quantile (min)",
        yaxis_title="empirical quantile (min)",
        xaxis=dict(range=[0, m_range_qq]),
        yaxis=dict(range=[0, m_range_qq]),
        showlegend=False,
        title="Q-Q plot vs Exp(μ̂)",
    )

    cA, cB = st.columns(2)
    with cA:
        st.plotly_chart(fig_hist, use_container_width=True,
                        config={"displayModeBar": False})
    with cB:
        st.plotly_chart(fig_qq, use_container_width=True,
                        config={"displayModeBar": False})

    with st.expander("Theory · why Exp(λ) and what the KS test means"):
        st.markdown(
            """
            Bitcoin mining is a **Poisson process** in continuous time.

            - Each SHA-256² evaluation is an i.i.d. Bernoulli trial with
              success probability p = T / 2²⁵⁶, where T is the target.
            - With effective hashrate H, successes arrive at rate λ = H · p.
            - Difficulty retargets every 2,016 blocks to keep λ ≈ 1 / 600 s,
              i.e. an expected inter-block time of 10 minutes.

            Inter-arrival times of a Poisson process are **Exp(λ)** with
            mean 1/λ. Two consequences we test here:

            1. **Coefficient of variation = 1.** σ/μ deviates from 1
               whenever the hashrate is non-stationary (e.g. a mining
               pool drops out, or after a difficulty retarget).
            2. **Kolmogorov–Smirnov test.** The statistic
               *D = sup |F̂_n(x) − F(x; μ̂)|* measures the worst gap
               between the empirical CDF and the fitted Exponential CDF.
               At α = 0.05, we cannot reject Exp when *p > 0.05*.

            The KS p-value here is loose because we estimate μ from the
            same sample (Lilliefors correction would tighten it), but it
            is the standard quick test in production mining diagnostics.
            """
        )

    # ── Live PoW Hunt + nonce distribution ─────────────────────────────
    section("Live PoW hunt · nonce search visualisation",
            kicker="3D space · empirical hash lottery")

    st.markdown(
        f"<div style='font-family:{MONO}; font-size:0.82rem; color:#7d8590; "
        f"line-height:1.6;'>"
        f"The nonce that solved the latest block, plotted in its native "
        f"2³² space alongside a Monte-Carlo sample of unsuccessful nonces. "
        f"Below: an empirical hash lottery run locally with <code>hashlib</code>, "
        f"and a uniformity test on the nonces of the recent {n_blocks} blocks."
        f"</div>",
        unsafe_allow_html=True,
    )

    # ── 3D scatter of the winning nonce in 2^32 space ─────────────

    winning_nonce = int(latest.get("nonce", 0) or 0)

    rng_m1 = np.random.default_rng(seed=0)
    n_bg = 1500
    bg_nonces = rng_m1.integers(0, 2**32, size=n_bg, dtype=np.int64)
    # Decompose each nonce into 3 coords: low/mid/high 10-12-10 bits
    def _decompose(n):
        return ((n & 0x3FF),                        # bits 0-9
                ((n >> 10) & 0xFFF),                # bits 10-21
                ((n >> 22) & 0x3FF))                # bits 22-31

    bg_xyz = np.array([_decompose(int(n)) for n in bg_nonces])
    wx, wy, wz = _decompose(winning_nonce)

    fig3d = go.Figure()
    fig3d.add_trace(go.Scatter3d(
        x=bg_xyz[:, 0], y=bg_xyz[:, 1], z=bg_xyz[:, 2],
        mode="markers",
        marker=dict(size=2, color="rgba(125, 133, 144, 0.30)"),
        name=f"Monte Carlo · {n_bg:,} random nonces",
        hovertemplate="random nonce sample<extra></extra>",
    ))
    fig3d.add_trace(go.Scatter3d(
        x=[wx], y=[wy], z=[wz],
        mode="markers+text",
        marker=dict(size=10, color=PALETTE["accent"],
                    symbol="diamond",
                    line=dict(color=PALETTE["bg"], width=1)),
        text=[f"  ← block {latest.get('height', 0):,}"],
        textposition="middle right",
        textfont=dict(family=MONO, size=11, color=PALETTE["accent"]),
        name=f"winning nonce = {winning_nonce:,}",
        hovertemplate="winning nonce: %{customdata}<extra></extra>",
        customdata=[winning_nonce],
    ))
    fig3d.update_layout(
        height=520,
        margin=dict(l=0, r=0, t=40, b=60),
        scene=dict(
            xaxis=dict(title="nonce bits 0..9", range=[0, 1024],
                       backgroundcolor=PALETTE["panel"],
                       gridcolor="rgba(125,133,144,0.15)",
                       color=PALETTE["muted"]),
            yaxis=dict(title="nonce bits 10..21", range=[0, 4096],
                       backgroundcolor=PALETTE["panel"],
                       gridcolor="rgba(125,133,144,0.15)",
                       color=PALETTE["muted"]),
            zaxis=dict(title="nonce bits 22..31", range=[0, 1024],
                       backgroundcolor=PALETTE["panel"],
                       gridcolor="rgba(125,133,144,0.15)",
                       color=PALETTE["muted"]),
            bgcolor=PALETTE["panel"],
        ),
        paper_bgcolor=PALETTE["panel"],
        legend=dict(
            orientation="h",
            x=0.5, xanchor="center",
            y=-0.05, yanchor="top",
            bgcolor="rgba(0,0,0,0)",
            font=dict(family=MONO, size=10, color=PALETTE["text"]),
        ),
        title=dict(text="Winning nonce in 2³² search space "
                        "(decomposed in 10·12·10-bit projection)",
                   font=dict(family="Inter, sans-serif", size=12),
                   x=0.5, xanchor="center"),
    )
    st.plotly_chart(fig3d, use_container_width=True,
                    config={"displayModeBar": False})

    # ── Nonce uniformity over recent blocks ───────────────────────
    section("Nonce uniformity · recent blocks",
            kicker="χ² test of uniformity on [0, 2³²)")

    nonces = np.array(
        [int(b.get("nonce", 0) or 0) for b in blocks if b.get("nonce") is not None],
        dtype=np.int64,
    )

    if len(nonces) >= 16:
        n_bins = 16
        edges = np.linspace(0, 2**32, n_bins + 1)
        obs_counts, _ = np.histogram(nonces, bins=edges)
        exp_counts = np.full(n_bins, len(nonces) / n_bins)
        chi2_n, p_n = stats.chisquare(obs_counts, exp_counts)
        ks_uni = stats.kstest(nonces / 2**32, "uniform")

        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Sample n", f"{len(nonces):,}")
        c2.metric("χ²", f"{chi2_n:.2f}", f"df = {n_bins - 1}")
        c3.metric("χ² p-value", f"{p_n:.3f}",
                  delta="uniform" if p_n > 0.05 else "non-uniform",
                  delta_color="normal" if p_n > 0.05 else "inverse")
        c4.metric("KS vs U[0, 2³²)", f"D = {ks_uni.statistic:.3f}",
                  delta=f"p = {ks_uni.pvalue:.3f}",
                  delta_color="normal" if ks_uni.pvalue > 0.05 else "inverse")

        fig_n = go.Figure()
        fig_n.add_trace(go.Histogram(
            x=nonces, xbins=dict(start=0, end=2**32, size=2**32 / n_bins),
            marker_color=PALETTE["accent"], opacity=0.78, marker_line_width=0,
            name="observed",
            hovertemplate="bin: %{x:.2e}<br>count: %{y}<extra></extra>",
        ))
        fig_n.add_hline(y=len(nonces) / n_bins, line_dash="dash",
                        line_color=PALETTE["info"], line_width=1.5,
                        annotation_text=f"uniform expectation = {len(nonces) / n_bins:.1f}",
                        annotation_position="top right",
                        annotation_font=dict(family=MONO, size=10,
                                             color=PALETTE["info"]))
        fig_n.update_layout(
            height=280,
            xaxis_title="nonce value (uniform on [0, 2³²) expected)",
            yaxis_title="count",
            showlegend=False,
            title="Nonce histogram across recent blocks",
        )
        st.plotly_chart(fig_n, use_container_width=True,
                        config={"displayModeBar": False})
    else:
        st.caption(f"need ≥ 16 blocks for uniformity test (have {len(nonces)}).")

    with st.expander("Theory · why nonces should be uniform and what "
                     "non-uniformity would reveal"):
        st.markdown(
            r"""
            Under the random-oracle model of SHA-256², miners exploring
            the nonce space are sampling uniformly from $[0, 2^{32})$ —
            **regardless of the search strategy**. This holds because:

            - Each candidate header $H_{\text{nonce}}$ produces a hash
              whose first $b$ bits are uniformly distributed on
              $\{0,1\}^b$ (SAC + uniformity of the hash family).
            - "Acceptable" nonces (those satisfying $H < T$) are
              themselves uniformly scattered in $[0, 2^{32})$.

            Therefore the nonces of accepted blocks should empirically
            look uniform over $[0, 2^{32})$. **Non-uniformity is a
            fingerprint**: some old ASICs scanned nonce ranges
            sequentially, so the first block they ever solved had a
            small nonce. Modern miners randomise their starting point,
            so this signature has mostly disappeared — but the test
            still catches stuck firmware and statistical anomalies.

            **What we test here.**

            - $\chi^2$ goodness-of-fit against the discrete uniform on
              16 equiprobable bins.
            - Kolmogorov–Smirnov against the continuous uniform on [0, 1)
              after dividing by $2^{32}$.

            Both should give $p > 0.05$ on any healthy sample of recent
            mainnet blocks.
            """
        )

    # ── Hash lottery (animated local mining) ──────────────────────────
    _render_hash_lottery(latest)


def _count_leading_zero_bits_bytes(h: bytes) -> int:
    """Count leading zero bits in a hash byte string, MSB-first."""
    n = 0
    for byte in h:
        if byte == 0:
            n += 8
        else:
            n += 8 - byte.bit_length()
            return n
    return n


def _render_hash_lottery(latest_block: dict) -> None:
    """Local-machine SHA-256² hash lottery: try N nonces, find best leading-zeros run.

    A visceral demonstration of what a miner actually does. We take the latest
    block header, replace the nonce field with random 4-byte values, recompute
    SHA-256², and search for a hash with N leading zero bits. The user picks N
    (a *toy* difficulty, e.g. 20 bits ≈ 1 in a million); on a laptop we can hit
    that in a few seconds.
    """
    import hashlib
    import secrets
    import time

    section("Hash lottery · empirical mining demo",
            kicker="local SHA-256² nonce search · live")

    st.markdown(
        f"""<div style='font-family:{MONO}; font-size:0.82rem;
        color:#7d8590; line-height:1.6;'>
        Pick a <strong>toy difficulty</strong> (N leading zero bits required)
        and watch your laptop play the role of a miner. Real Bitcoin needs
        ~<strong>74 leading zero bits</strong>; we keep N modest so it finishes
        in seconds. The mining loop runs locally with
        <code>hashlib.sha256(hashlib.sha256(header).digest()).digest()</code>
        on random 4-byte nonces. The difference between this and a real ASIC
        is purely <em>scale</em> — same primitive, same probability law.
        </div>""",
        unsafe_allow_html=True,
    )

    # Reconstruct the 80-byte header template from the latest block.
    # We use the API-reported nonce position by treating the last 4 bytes as the
    # nonce slot (which is the standard Bitcoin layout).
    try:
        from api.blockchain_client import get_block_header_hex
        header_hex = get_block_header_hex(latest_block["id"])
        header_raw = bytes.fromhex(header_hex)
    except Exception:
        st.warning("could not fetch header for lottery — try again next refresh.")
        return

    cA, cB, cC = st.columns([2, 1, 1])
    with cA:
        target_zeros = st.slider(
            "Required leading zero bits  N",
            min_value=8, max_value=28, value=20, step=1,
            key="hashlot_N",
            help="Toy difficulty. Real BTC requires ≈74. Each +1 bit roughly doubles the expected hashes.",
        )
    with cB:
        batch_size = st.select_slider(
            "Batch size",
            options=[1_000, 5_000, 10_000, 25_000],
            value=5_000, key="hashlot_batch",
            format_func=lambda x: f"{x:,}",
        )
    with cC:
        max_batches = st.select_slider(
            "Max batches",
            options=[10, 25, 50, 100, 200],
            value=50, key="hashlot_max",
        )

    expected_hashes = 2 ** target_zeros
    st.caption(
        f"Expected attempts at N = {target_zeros}: ≈ 2^{target_zeros} = {expected_hashes:,}. "
        f"Will run up to {batch_size * max_batches:,} attempts before stopping."
    )

    run = st.button("⛏  Start mining", type="primary", key="hashlot_run")

    if not run:
        return

    # Live mining loop with st.empty() placeholders.
    status_box = st.empty()
    hash_box = st.empty()
    chart_box = st.empty()

    rng = secrets.SystemRandom()
    start_t = time.time()
    n_hashes = 0
    best_zeros = 0
    best_hash = b"\xff" * 32
    best_nonce = 0
    progress_bits = []                # for the bar chart

    found = False
    for _batch_i in range(int(max_batches)):
        # Inner loop is pure Python + hashlib — no Streamlit calls.
        for _ in range(int(batch_size)):
            nonce_bytes = rng.randrange(0, 2**32).to_bytes(4, "little")
            test_header = header_raw[:76] + nonce_bytes
            h = hashlib.sha256(hashlib.sha256(test_header).digest()).digest()
            n_hashes += 1
            zeros = _count_leading_zero_bits_bytes(h)
            if zeros > best_zeros:
                best_zeros = zeros
                best_hash = h
                best_nonce = int.from_bytes(nonce_bytes, "little")
                if zeros >= target_zeros:
                    found = True
                    break

        progress_bits.append(best_zeros)

        elapsed = time.time() - start_t
        rate = n_hashes / max(elapsed, 1e-6)

        # ── status pills row ────────────────────────────────────────
        color = PALETTE["green"] if found else (
            PALETTE["accent"] if best_zeros >= target_zeros - 2
            else PALETTE["info"])

        def _pill(label: str, value_html: str, accent: str) -> str:
            return (
                f"<div style='flex:1;min-width:140px;background:#161b22;"
                f"border:1px solid #30363d;border-left:3px solid {accent};"
                f"border-radius:5px;padding:0.55rem 0.85rem;'>"
                f"<div style='font-family:{MONO};font-size:0.66rem;"
                f"color:#7d8590;text-transform:uppercase;letter-spacing:0.08em;'>"
                f"{label}</div>"
                f"<div style='font-family:{MONO};font-size:1.15rem;"
                f"font-weight:600;color:#e6edf3;'>{value_html}</div></div>"
            )

        status_html = (
            "<div style='display:flex;gap:0.8rem;flex-wrap:wrap;margin:0.5rem 0;'>"
            + _pill("hashes tried", f"{n_hashes:,}", PALETTE['accent'])
            + _pill("hash rate",
                    f"{rate:,.0f} <span style='font-size:0.75rem;color:#7d8590;'>H/s</span>",
                    PALETTE['info'])
            + _pill("best leading zeros",
                    f"<span style='color:{color};'>{best_zeros} / {target_zeros}</span>",
                    color)
            + _pill("elapsed",
                    f"{elapsed:,.1f}<span style='font-size:0.75rem;color:#7d8590;'> s</span>",
                    PALETTE['purple'])
            + "</div>"
        )
        status_box.markdown(status_html, unsafe_allow_html=True)

        # ── best hash display ──────────────────────────────────────
        hex_str = best_hash.hex()
        # Color the leading zeros green, the rest grey
        zero_chars = best_zeros // 4
        leading = hex_str[:zero_chars]
        tail = hex_str[zero_chars:]
        hash_html = (
            f"<div style='font-family:{MONO};background:#0d1117;"
            f"border:1px solid #30363d;border-radius:6px;padding:0.9rem 1.1rem;"
            f"margin:0.3rem 0;word-break:break-all;line-height:1.5;'>"
            f"<div style='font-size:0.66rem;color:#7d8590;"
            f"text-transform:uppercase;letter-spacing:0.08em;margin-bottom:0.4rem;'>"
            f"best hash so far · nonce = {best_nonce:,}</div>"
            f"<div style='font-size:0.95rem;'>"
            f"<span style='color:{PALETTE['green']};font-weight:600;'>{leading}</span>"
            f"<span style='color:#7d8590;'>{tail}</span>"
            f"</div></div>"
        )
        hash_box.markdown(hash_html, unsafe_allow_html=True)

        # ── progress chart: max leading zeros over batches ────────
        if len(progress_bits) >= 2:
            import plotly.graph_objects as go
            fig = go.Figure()
            fig.add_trace(go.Scatter(
                x=list(range(1, len(progress_bits) + 1)),
                y=progress_bits, mode="lines+markers",
                line=dict(color=PALETTE["accent"], width=2),
                marker=dict(size=5),
                fill="tozeroy",
                fillcolor="rgba(247, 147, 26, 0.10)",
                hovertemplate="batch %{x}<br>best zeros: %{y}<extra></extra>",
                name="best leading zeros",
            ))
            fig.add_hline(
                y=target_zeros, line_dash="dash",
                line_color=PALETTE["green"], line_width=1.5,
                annotation_text=f"target N = {target_zeros}",
                annotation_position="top right",
                annotation_font=dict(family=MONO, size=10,
                                     color=PALETTE["green"]),
            )
            fig.update_layout(
                height=200,
                xaxis_title="batch",
                yaxis_title="leading zero bits",
                yaxis=dict(range=[0, max(target_zeros + 2, best_zeros + 2)]),
                margin=dict(l=50, r=20, t=10, b=40),
                showlegend=False,
            )
            chart_box.plotly_chart(fig, use_container_width=True,
                                   config={"displayModeBar": False})

        if found:
            break

        # let the UI breathe so the user sees the animation
        time.sleep(0.04)

    # ── final outcome ──────────────────────────────────────────
    elapsed = time.time() - start_t
    rate = n_hashes / max(elapsed, 1e-6)

    if found:
        st.success(
            f"✓  **BLOCK FOUND** after {n_hashes:,} attempts in {elapsed:.2f} s "
            f"({rate:,.0f} H/s).  Nonce = {best_nonce:,}, "
            f"hash has {best_zeros} leading zero bits "
            f"(target was {target_zeros})."
        )
        st.balloons()
    else:
        st.warning(
            f"Timed out after {n_hashes:,} attempts ({elapsed:.2f} s, "
            f"{rate:,.0f} H/s).  Best hash found has {best_zeros} leading "
            f"zero bits, target was {target_zeros}. "
            f"Try a lower N, or increase the max batches."
        )

    with st.expander("Theory · what this demo is showing"):
        st.markdown(
            rf"""
            **What just happened.** Your CPU computed
            $\sim 10^{{{int(np.log10(max(n_hashes, 1))):d}}}$ instances of
            SHA-256², each on a different candidate header (varying only the
            last 4 bytes = nonce slot). The empirical hash rate measured
            here is $\sim$ {rate:,.0f} H/s.

            **How this compares to real mining.** A modern ASIC like the
            Bitmain Antminer S21 reaches $\sim 2 \times 10^{{14}}$ H/s — that
            is **~7–8 orders of magnitude faster** than a CPU. The entire
            Bitcoin network at $H \approx 800$ EH/s is doing
            $8 \times 10^{{20}}$ hashes/sec. Same primitive, same probability
            law: each hash is an i.i.d. trial with success probability
            $p = T / 2^{{256}}$.

            **The exponential cost.** Each additional bit of difficulty
            (one more required leading zero) **doubles** the expected number
            of hashes. From {target_zeros} bits to 74 bits (current
            mainnet) is a factor of $2^{{{74 - target_zeros}}} \approx
            {2 ** (74 - target_zeros):.2e}$ more attempts. This exponential
            blow-up is what makes Bitcoin's security work: an attacker who
            owns 10% of the global hashrate still needs 10% of
            $8 \times 10^{{20}}$ hashes/sec to compete, which is currently
            economically infeasible (M6).
            """
        )
