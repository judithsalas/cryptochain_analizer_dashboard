"""
M2 · Block Header Analyzer

Forensic-style view of a single Bitcoin block header:
80 raw bytes laid out as [version | prev_hash | merkle_root |
timestamp | bits | nonce], then the local computation of
SHA256(SHA256(header)) shown step by step and compared to the
target threshold encoded by `bits`.

This is the canonical Bitcoin Core PoW check (consensus.cpp,
CheckProofOfWork) reproduced in pure Python.

References:
    Nakamoto 2008, §2 (Hash chain) and §4 (Proof-of-Work)
    Bitcoin Core: src/consensus/validation.h
    BIP 30 / BIP 34 (block header semantics)
"""

import datetime
import hashlib
import struct

import numpy as np
import plotly.graph_objects as go
import streamlit as st

from api.blockchain_client import (
    get_block,
    get_block_header_hex,
    get_latest_block_hash,
)
from api.ui import MONO, PALETTE, render_hexdump, section

# ── Cryptographic primitives ───────────────────────────────────────────────

def bits_to_target_int(bits: int) -> int:
    """Compact 'bits' → 256-bit target integer."""
    exponent = bits >> 24
    mantissa = bits & 0x007FFFFF
    return mantissa * (256 ** (exponent - 3))


def parse_header(header_hex: str) -> dict:
    """Parse the 80-byte little-endian Bitcoin block header.

    Returns hashes in display (big-endian) order to match block
    explorers; `version`, `timestamp`, `bits`, `nonce` are integers.
    """
    raw = bytes.fromhex(header_hex)
    assert len(raw) == 80, f"Expected 80 bytes, got {len(raw)}"

    version     = struct.unpack("<I", raw[0:4])[0]
    prev_hash   = raw[4:36][::-1].hex()       # display order
    merkle_root = raw[36:68][::-1].hex()      # display order
    timestamp   = struct.unpack("<I", raw[68:72])[0]
    bits        = struct.unpack("<I", raw[72:76])[0]
    nonce       = struct.unpack("<I", raw[76:80])[0]

    return {
        "version":     version,
        "prev_hash":   prev_hash,
        "merkle_root": merkle_root,
        "timestamp":   timestamp,
        "bits":        bits,
        "nonce":       nonce,
    }


def verify_pow(header_hex: str, bits: int):
    """Compute SHA256² and check it is below the decoded target.

    Returns: (computed_hash_display, target_hex, is_valid,
              leading_zero_bits, first_sha256_display).
    """
    raw = bytes.fromhex(header_hex)
    first  = hashlib.sha256(raw).digest()
    second = hashlib.sha256(first).digest()

    computed = second[::-1].hex()      # display (big-endian)
    first_disp = first[::-1].hex()
    target_int = bits_to_target_int(bits)
    target_hex = f"{target_int:064x}"

    hash_int = int(computed, 16)
    is_valid = hash_int < target_int

    if hash_int == 0:
        lz = 256
    else:
        lz = 255 - hash_int.bit_length()

    return computed, target_hex, is_valid, lz, first_disp


# ── Hash vs target visualization ───────────────────────────────────────────

def _binary_first_n(hex_str: str, n_bits: int = 80) -> list[int]:
    """Return the first n_bits of hex_str as a 0/1 list."""
    val = int(hex_str, 16)
    bit_len = len(hex_str) * 4
    bits = []
    for i in range(n_bits):
        idx = bit_len - 1 - i  # MSB first
        bits.append((val >> idx) & 1)
    return bits


def render_hash_vs_target(hash_hex: str, target_hex: str, n_bits: int = 80) -> None:
    """Stack two bit rows: actual block hash above the target threshold.

    Both shown MSB-first so leading zeros are on the left.
    """
    hash_bits = _binary_first_n(hash_hex, n_bits)
    target_bits = _binary_first_n(target_hex, n_bits)

    fig = go.Figure()
    xs = list(range(n_bits))

    # Hash row
    fig.add_trace(go.Bar(
        x=xs, y=[1] * n_bits, base=[1] * n_bits,
        marker_color=[PALETTE["accent"] if b else "#21262d" for b in hash_bits],
        marker_line_width=0, showlegend=False,
        hovertemplate="hash · bit %{x}<extra></extra>",
    ))
    # Target row
    fig.add_trace(go.Bar(
        x=xs, y=[1] * n_bits, base=[0] * n_bits,
        marker_color=[PALETTE["bad"] if b else "#21262d" for b in target_bits],
        marker_line_width=0, showlegend=False,
        hovertemplate="target · bit %{x}<extra></extra>",
    ))

    fig.update_layout(
        height=110, bargap=0.05, barmode="stack",
        margin=dict(l=10, r=10, t=10, b=20),
        xaxis=dict(showticklabels=False, showgrid=False, zeroline=False,
                   range=[-1, n_bits]),
        yaxis=dict(showticklabels=False, showgrid=False, zeroline=False,
                   range=[0, 2.2]),
        plot_bgcolor=PALETTE["panel"], paper_bgcolor=PALETTE["panel"],
        annotations=[
            dict(x=-0.02, y=1.5, xref="x", yref="y",
                 text="hash", showarrow=False, xanchor="right",
                 font=dict(family=MONO, size=10, color=PALETTE["muted"])),
            dict(x=-0.02, y=0.5, xref="x", yref="y",
                 text="target", showarrow=False, xanchor="right",
                 font=dict(family=MONO, size=10, color=PALETTE["muted"])),
        ],
    )
    return fig


# ── Render ─────────────────────────────────────────────────────────────────

def render() -> None:
    from api.ui import PALETTE, module_hero
    module_hero(
        "M2", "Block Header Analyzer",
        "80-byte hexdump · local SHA-256² verification · Avalanche Lab (SAC)",
        PALETTE["info"],
    )
    section("80-byte block header · local SHA-256² verification",
            kicker="m2 · block header analyzer")

    col_a, col_b, col_c = st.columns([4, 1, 1])
    with col_a:
        block_hash_input = st.text_input(
            "Block hash (empty → tip)",
            placeholder="0000000000000000000…",
            key="m2_hash",
            label_visibility="collapsed",
        )
    with col_b:
        use_latest = st.button("↓ tip", key="m2_latest")
    with col_c:
        analyse = st.button("▶ analyse", key="m2_analyze",
                            type="primary" if not use_latest else "secondary")

    # Auto-load on first render with the latest tip.
    auto_load = "m2_loaded" not in st.session_state
    if not (use_latest or analyse or auto_load):
        st.info("enter a block hash or click ↓ tip to fetch the latest block.")
        return

    st.session_state["m2_loaded"] = True

    with st.spinner("fetching block header …"):
        try:
            if use_latest or auto_load or not block_hash_input.strip():
                block_hash = get_latest_block_hash()
            else:
                block_hash = block_hash_input.strip()
            header_hex = get_block_header_hex(block_hash)
            block_data = get_block(block_hash)
        except Exception as exc:
            st.error(f"API error: {exc}")
            return

    fields = parse_header(header_hex)
    bits_val = fields["bits"]
    computed_hash, target_hex, is_valid, lz, first_sha = verify_pow(
        header_hex, bits_val
    )

    # ── KPI strip ──────────────────────────────────────────────────────
    section("Block summary", kicker="header fields")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Height", f"{block_data.get('height', 0):,}")
    c2.metric("Tx count", f"{block_data.get('tx_count', 0):,}")
    c3.metric("Leading zero bits", f"{lz}")
    c4.metric("PoW", "VALID ✓" if is_valid else "INVALID ✗",
              delta=None,
              delta_color=("normal" if is_valid else "inverse"))

    # ── Hexdump ────────────────────────────────────────────────────────
    section("Raw 80 bytes · field map",
            kicker="version 4B │ prev 32B │ merkle 32B │ time 4B │ bits 4B │ nonce 4B")
    render_hexdump(header_hex)

    # ── Parsed fields table ────────────────────────────────────────────
    section("Parsed fields", kicker="little-endian → human-readable")
    dt = datetime.datetime.utcfromtimestamp(fields["timestamp"]).strftime(
        "%Y-%m-%d %H:%M:%S UTC"
    )
    target_int = bits_to_target_int(bits_val)
    work = (1 << 256) // (target_int + 1) if target_int else 0
    expected_attempts = 2 ** 256 // (target_int + 1) if target_int else 0

    rows = [
        ("version",     f"0x{fields['version']:08x}",
         "bit-flag mask · BIP 9 signalling"),
        ("prev_hash",   fields["prev_hash"],
         "SHA-256² of previous block header"),
        ("merkle_root", fields["merkle_root"],
         "commitment to all transactions"),
        ("timestamp",   f"{fields['timestamp']}  ·  {dt}",
         "miner-reported, ±2h tolerated"),
        ("bits",        f"0x{bits_val:08x}",
         f"compact target  →  exponent={bits_val >> 24}, "
         f"mantissa=0x{bits_val & 0x007FFFFF:06x}"),
        ("nonce",       f"{fields['nonce']:,}  (0x{fields['nonce']:08x})",
         "32-bit search variable"),
    ]
    md = (
        "<table style='font-family:" + MONO + "; font-size:0.78rem; "
        "width:100%; border-collapse:collapse; color:#e6edf3;'>"
        "<thead><tr style='border-bottom:1px solid #30363d;'>"
        "<th style='text-align:left; padding:0.4rem 0.6rem; color:#7d8590; "
        "font-weight:500;'>FIELD</th>"
        "<th style='text-align:left; padding:0.4rem 0.6rem; color:#7d8590; "
        "font-weight:500;'>VALUE</th>"
        "<th style='text-align:left; padding:0.4rem 0.6rem; color:#7d8590; "
        "font-weight:500;'>NOTE</th></tr></thead><tbody>"
    )
    for name, value, note in rows:
        md += (
            "<tr style='border-bottom:1px solid #21262d;'>"
            f"<td style='padding:0.45rem 0.6rem; color:#f7931a; "
            f"vertical-align:top;'>{name}</td>"
            f"<td style='padding:0.45rem 0.6rem; word-break:break-all; "
            f"vertical-align:top;'>{value}</td>"
            f"<td style='padding:0.45rem 0.6rem; color:#7d8590; "
            f"font-size:0.74rem; vertical-align:top;'>{note}</td>"
            "</tr>"
        )
    md += "</tbody></table>"
    st.markdown(md, unsafe_allow_html=True)

    # ── PoW verification step by step ──────────────────────────────────
    section("Local PoW verification",
            kicker="hashlib · double-SHA256")

    st.markdown(
        f"<div style='font-family:{MONO}; font-size:0.78rem; color:#7d8590; "
        f"margin-bottom:0.2rem;'>"
        f"<span style='color:#e6edf3;'>step 1 ·</span> first SHA-256 "
        f"of the 80-byte header"
        f"</div>",
        unsafe_allow_html=True,
    )
    st.code(first_sha, language=None)

    st.markdown(
        f"<div style='font-family:{MONO}; font-size:0.78rem; color:#7d8590; "
        f"margin-top:0.6rem; margin-bottom:0.2rem;'>"
        f"<span style='color:#e6edf3;'>step 2 ·</span> second SHA-256 "
        f"(reversed for display)"
        f"</div>",
        unsafe_allow_html=True,
    )
    st.code(computed_hash, language=None)

    st.markdown(
        f"<div style='font-family:{MONO}; font-size:0.78rem; color:#7d8590; "
        f"margin-top:0.6rem; margin-bottom:0.2rem;'>"
        f"<span style='color:#e6edf3;'>step 3 ·</span> decoded target "
        f"from <code>bits</code>"
        f"</div>",
        unsafe_allow_html=True,
    )
    st.code(target_hex, language=None)

    # ── Hash vs target bit comparison ──────────────────────────────────
    section("Hash vs target · first 80 bits (MSB-first)",
            kicker="orange = 1 in hash · red = 1 in target")
    fig = render_hash_vs_target(computed_hash, target_hex, n_bits=80)
    st.plotly_chart(fig, use_container_width=True,
                    config={"displayModeBar": False})

    if is_valid:
        st.markdown(
            f"<div style='font-family:{MONO}; font-size:0.85rem; color:#3fb950; "
            f"background:#161b22; border:1px solid #30363d; "
            f"border-left:3px solid #3fb950; "
            f"padding:0.6rem 0.9rem; border-radius:4px;'>"
            f"VALID · hash &lt; target (hash = {computed_hash[:16]}… , "
            f"target = {target_hex[:16]}…)"
            f"</div>",
            unsafe_allow_html=True,
        )
    else:
        st.error("INVALID · hash exceeds target (this should be impossible "
                 "for an accepted block; check the input).")

    # Mining-effort context
    st.markdown(
        f"<div style='font-family:{MONO}; font-size:0.78rem; color:#7d8590; "
        f"margin-top:0.7rem; line-height:1.6;'>"
        f"<span style='color:#e6edf3;'>expected hashes per block</span> "
        f"≈ 2²⁵⁶ / (T + 1) ≈ <code>2^{int(np.log2(float(expected_attempts))) if expected_attempts else 0}</code> "
        f"(~ {expected_attempts:.2e} attempts)<br/>"
        f"<span style='color:#e6edf3;'>chainwork added by this block</span> "
        f"≈ <code>2^{int(np.log2(float(work))) if work else 0}</code>"
        f"</div>",
        unsafe_allow_html=True,
    )

    with st.expander("Theory · the consensus rule, pen-and-paper"):
        st.markdown(
            f"""
            Bitcoin's consensus rule for a block header `H` is:

            ```
            SHA-256(SHA-256(H))   <   T(bits)
            ```

            where `T(bits)` is the 256-bit threshold encoded by the 4-byte
            `bits` field as

            ```
            T  =  mantissa · 256^(exponent − 3)
            exponent = bits >> 24
            mantissa = bits & 0x007FFFFF
            ```

            A miner varies the 4-byte `nonce` (and, when exhausted, the
            extranonce inside the coinbase, which changes the merkle root)
            until the inequality holds. Because SHA-256 is a uniform random
            oracle in practice, each attempt succeeds with probability
            `T / 2²⁵⁶`, so the expected number of attempts per block is

            ```
            E[N] ≈ 2²⁵⁶ / T ≈ 2^(256 − log₂T) = 2^(work_bits)
            ```

            For this block that is **2^{int(np.log2(float(expected_attempts))) if expected_attempts else 0}** hashes
            (≈ {expected_attempts:.2e} attempts on average).
            The chainwork accumulated equals 2²⁵⁶ / (T + 1) and is what
            Bitcoin Core uses to choose the heaviest chain (not the longest).
            """
        )

    # ── Avalanche Lab (SAC empirical test) ─────────────────────────────
    from modules.m2_avalanche import render_avalanche_lab
    render_avalanche_lab(header_hex)
