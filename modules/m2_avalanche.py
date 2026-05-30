"""
Avalanche Lab · empirical Strict Avalanche Criterion (SAC) test for SHA-256²

Demonstrates the pseudorandom-function behaviour of the hash function that
underpins every probabilistic argument in the rest of the dashboard:

    · Poisson mining model (M1, M4)
    · Nakamoto §11 attack analysis (M6)
    · Merkle commitment binding (M5)

Approach
--------
For an idealised random oracle H : {0,1}* → {0,1}^256, inputs x and
x' = x ⊕ e_i differing in a single bit must produce outputs whose XOR is
uniformly distributed over {0,1}^256. Hence the number of bits that change
in the output is

    X ~ Bin(256, ½),   E[X] = 128,   σ_X = 8.

We run N random single-bit flips of the live block header, count the
number of output bits changed in SHA-256²(H) vs SHA-256²(H ⊕ e_i), and
test the resulting empirical distribution against Bin(256, ½) with χ².

Reference: Webster & Tavares, "On the design of S-boxes", CRYPTO '85.
"""

from __future__ import annotations

import hashlib

import numpy as np
import plotly.graph_objects as go
import streamlit as st
from scipy import stats

from api.ui import MONO, PALETTE, section

# ── Cryptographic helpers ──────────────────────────────────────────────────

def _sha256d(data: bytes) -> bytes:
    """Bitcoin's double SHA-256."""
    return hashlib.sha256(hashlib.sha256(data).digest()).digest()


def _flip_bit(b: bytes, bit_idx: int) -> bytes:
    """Flip bit `bit_idx` (0..len(b)*8-1) of a byte string, MSB-first."""
    byte_idx, bit_in_byte = divmod(bit_idx, 8)
    mutated = bytearray(b)
    mutated[byte_idx] ^= (1 << (7 - bit_in_byte))
    return bytes(mutated)


def _hash_to_grid(h: bytes) -> np.ndarray:
    """Return a 16x16 array of 0/1 bits from a 32-byte hash, MSB-first."""
    bits = np.unpackbits(np.frombuffer(h, dtype=np.uint8))
    return bits.reshape(16, 16)


def _bit_diff_count(a: bytes, b: bytes) -> int:
    """Hamming distance in bits between two equal-length byte strings."""
    return sum(bin(x ^ y).count("1") for x, y in zip(a, b))


# ── Single-flip visualisation ──────────────────────────────────────────────

def _render_single_flip(raw: bytes, bit_idx: int) -> int:
    """Render the (hash, hash⊕flip, XOR diff) triple. Returns #bits changed."""
    original = _sha256d(raw)
    mutated = _sha256d(_flip_bit(raw, bit_idx))

    grid_a = _hash_to_grid(original)
    grid_b = _hash_to_grid(mutated)
    diff = (grid_a != grid_b).astype(int)
    n_changed = int(diff.sum())

    cA, cB, cC = st.columns(3)
    titles = ("SHA-256²(H)", "SHA-256²(H ⊕ e_i)", "XOR · changed bits")
    for col, grid, title in zip((cA, cB, cC), (grid_a, grid_b, diff), titles):
        color = PALETTE["accent"] if title.startswith("XOR") else PALETTE["info"]
        fig = go.Figure(go.Heatmap(
            z=grid,
            colorscale=[[0, "#21262d"], [1, color]],
            showscale=False,
            hovertemplate="bit (%{x},%{y}) = %{z}<extra></extra>",
        ))
        fig.update_layout(
            title=dict(text=title, font=dict(family=MONO, size=11),
                       x=0.5, xanchor="center"),
            height=260, margin=dict(l=4, r=4, t=34, b=4),
            xaxis=dict(visible=False, scaleanchor="y"),
            yaxis=dict(visible=False, autorange="reversed"),
            paper_bgcolor=PALETTE["panel"], plot_bgcolor=PALETTE["panel"],
        )
        col.plotly_chart(fig, use_container_width=True,
                         config={"displayModeBar": False})

    return n_changed


# ── Batch SAC test ─────────────────────────────────────────────────────────

def _run_sac_test(raw: bytes, N: int, seed: int = 0) -> tuple:
    """Run N random single-bit flips, return (counts, mu, sigma, chi2, chi_p)."""
    n_bits = len(raw) * 8
    original = _sha256d(raw)
    rng = np.random.default_rng(seed=seed)

    counts = np.empty(N, dtype=int)
    for i in range(N):
        idx = int(rng.integers(0, n_bits))
        counts[i] = _bit_diff_count(original, _sha256d(_flip_bit(raw, idx)))

    mu_hat = float(counts.mean())
    sigma_hat = float(counts.std(ddof=1))

    # χ² against Bin(256, ½), pooling bins with E_i < 5
    bin_edges = np.arange(96, 161, 4)            # 16 bins centred on 128
    obs, _ = np.histogram(counts, bins=bin_edges)
    bin_dist = stats.binom(256, 0.5)
    exp = (np.array([bin_dist.cdf(b - 1) for b in bin_edges[1:]]) -
           np.array([bin_dist.cdf(b - 1) for b in bin_edges[:-1]])) * N
    mask = exp >= 5
    if mask.sum() >= 2:
        obs_m = obs[mask].astype(float)
        exp_m = exp[mask].astype(float)
        # scipy.stats.chisquare requires equal totals up to ~1e-8 — pooling
        # bins (mask) loses a bit of mass, so we renormalise expected to match.
        exp_m *= obs_m.sum() / exp_m.sum()
        chi2, chi_p = stats.chisquare(obs_m, exp_m)
    else:
        chi2, chi_p = float("nan"), float("nan")

    return counts, mu_hat, sigma_hat, chi2, chi_p


# ── Top-level render ───────────────────────────────────────────────────────

def render_avalanche_lab(header_hex: str) -> None:
    """Render the full Avalanche Lab panel inside any module."""
    section("Avalanche Lab · Strict Avalanche Criterion (SAC) test",
            kicker="empirical hash property — Webster & Tavares 1985")

    st.markdown(
        f"<div style='font-family:{MONO}; font-size:0.82rem; color:#7d8590; "
        f"line-height:1.6;'>"
        f"For an ideal random oracle, flipping <strong>one</strong> input bit "
        f"changes each output bit independently with probability ½. "
        f"The number of changed output bits should follow "
        f"<code>Bin(256, ½)</code> with μ = 128 and σ = 8."
        f"</div>",
        unsafe_allow_html=True,
    )

    raw = bytes.fromhex(header_hex)
    n_bits = len(raw) * 8     # 640 bits in 80-byte Bitcoin header

    # ── single-flip controls ────────────────────────────────────────
    col_a, col_b = st.columns([1, 3])
    with col_a:
        bit_idx = st.number_input(
            f"Bit to flip (0..{n_bits - 1})",
            min_value=0, max_value=n_bits - 1, value=0, step=1,
            key="aval_bit_idx",
        )
    n_changed = _render_single_flip(raw, int(bit_idx))
    with col_b:
        z_score = (n_changed - 128) / 8.0
        verdict_color = PALETTE["green"] if abs(z_score) < 2.0 else PALETTE["warn"]
        st.markdown(
            f"<div style='font-family:{MONO}; font-size:0.85rem; color:#7d8590; "
            f"line-height:1.7; padding-top:0.5rem;'>"
            f"flipping bit <span style='color:#e6edf3;'><strong>{bit_idx}</strong></span> "
            f"(out of {n_bits}) changes "
            f"<span style='color:{verdict_color};'><strong>{n_changed} / 256</strong></span> "
            f"bits of the SHA-256² output<br/>"
            f"z-score relative to N(128, 8) ≈ "
            f"<span style='color:{verdict_color};'><strong>{z_score:+.2f}</strong></span> "
            f"({'within' if abs(z_score) < 2.0 else 'outside'} 2σ band)"
            f"</div>",
            unsafe_allow_html=True,
        )

    # ── batch SAC test ──────────────────────────────────────────────
    section("Empirical SAC distribution",
            kicker="N random single-bit flips → histogram of #bits changed")

    col_n, col_seed = st.columns([3, 1])
    with col_n:
        N = st.slider("Number of random flips  N", 50, 1000, 200,
                      step=50, key="aval_n")
    with col_seed:
        seed = st.number_input("RNG seed", min_value=0, max_value=2**31 - 1,
                               value=42, step=1, key="aval_seed")

    with st.spinner(f"running {N} single-bit flips · computing SHA-256² each …"):
        counts, mu_hat, sigma_hat, chi2, chi_p = _run_sac_test(raw, N, int(seed))

    verdict = ("PASS · SAC empirically satisfied" if chi_p > 0.05
               else "REJECT · deviation from Bin(256, ½)")

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("μ̂  bits changed", f"{mu_hat:.2f}", "ideal: 128.00")
    c2.metric("σ̂", f"{sigma_hat:.2f}", "ideal: 8.00")
    c3.metric("χ²", f"{chi2:.2f}")
    c4.metric("χ² p-value", f"{chi_p:.3f}",
              delta=verdict,
              delta_color="normal" if chi_p > 0.05 else "inverse")

    # histogram + binomial reference (PMF rescaled to histogram counts)
    fig = go.Figure()
    fig.add_trace(go.Histogram(
        x=counts,
        xbins=dict(start=int(counts.min()) - 0.5,
                   end=int(counts.max()) + 0.5, size=1),
        marker_color=PALETTE["accent"], opacity=0.78, marker_line_width=0,
        name="observed",
        hovertemplate="bits changed: %{x}<br>count: %{y}<extra></extra>",
    ))
    x_ref = np.arange(96, 161)
    y_ref = stats.binom.pmf(x_ref, 256, 0.5) * N
    fig.add_trace(go.Scatter(
        x=x_ref, y=y_ref, mode="lines",
        line=dict(color=PALETTE["info"], width=2, dash="dash"),
        name="Bin(256, ½) · expected",
        hovertemplate="bits: %{x}<br>expected: %{y:.2f}<extra></extra>",
    ))
    fig.add_vline(
        x=128, line_dash="dot", line_color=PALETTE["muted"], line_width=1,
        annotation_text="μ = 128", annotation_position="top right",
        annotation_font=dict(family=MONO, size=10, color=PALETTE["muted"]),
    )
    fig.update_layout(
        height=320,
        xaxis_title="number of output bits changed (out of 256)",
        yaxis_title="count",
        legend=dict(x=0.65, y=0.95, bgcolor="rgba(13,17,23,0.6)"),
        bargap=0.05,
    )
    st.plotly_chart(fig, use_container_width=True,
                    config={"displayModeBar": False})

    with st.expander("Theory · Strict Avalanche Criterion (Webster & Tavares 1985)"):
        verdict_phrase = "cannot reject" if chi_p > 0.05 else "reject"
        st.markdown(
            rf"""
            For an idealised random oracle $H : \{{0,1\}}^* \to \{{0,1\}}^{{256}}$,
            inputs $x$ and $x' = x \oplus e_i$ differing in a single bit
            should produce outputs whose XOR is uniformly distributed over
            $\{{0,1\}}^{{256}}$. Therefore the **number of bits that change**
            in the output is

            $$
            X \sim \mathrm{{Bin}}(256, \tfrac{{1}}{{2}}), \quad
            \mathbb{{E}}[X] = 128, \quad
            \sigma_X = \sqrt{{256 \cdot \tfrac{{1}}{{4}}}} = 8.
            $$

            **Strict Avalanche Criterion (SAC).** $H$ satisfies SAC iff
            flipping any single input bit changes each output bit with
            probability exactly $\tfrac{{1}}{{2}}$. Empirically this means
            the histogram of $X$ over many single-bit flips should be
            indistinguishable from $\mathrm{{Bin}}(256, \tfrac{{1}}{{2}})$.

            **What the χ² test says here.** With p-value = **{chi_p:.3f}**,
            we **{verdict_phrase}** the null hypothesis that the bit-flip
            counts follow $\mathrm{{Bin}}(256, \tfrac{{1}}{{2}})$. This is a
            direct empirical validation of SHA-256's pseudorandom-function
            behaviour, and underpins every probabilistic argument used
            elsewhere in the dashboard:

            - the Poisson model of mining in **M1** / **M4** assumes that
              SHA-256² is statistically indistinguishable from a uniform
              random oracle;
            - the Nakamoto §11 attack analysis in **M6** uses the same
              i.i.d. Bernoulli-trials abstraction;
            - the Merkle commitment binding in **M5** is meaningful only
              if SHA-256² is collision-resistant — SAC is a necessary
              (not sufficient) condition.

            **Why χ² over the raw mean.** The mean alone catches gross
            bias; the χ² test also catches *distributional* anomalies
            (e.g. bimodal distributions that average to 128 but reveal
            a structural defect). Both should pass for SHA-256²; if
            either fails, the fault is in the implementation, not the
            primitive.
            """
        )
