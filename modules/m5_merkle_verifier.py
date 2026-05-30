"""
M5 · Merkle Proof Verifier

Pick any transaction in a Bitcoin block and verify its **Merkle proof**
step by step — the same SPV check used by every light wallet in the
ecosystem (Nakamoto 2008, §8).

The point of M5 is to make a single fact visible:

> A 32-byte hash in the block header (`merkle_root`) commits to all
> N transactions of that block, and any one of them can be proved
> included with only ⌈log₂ N⌉ extra hashes.

Byte-order convention
---------------------
Bitcoin stores hashes in *internal* (little-endian) order on the wire;
block explorers and APIs print them in *display* (reversed) order.
This module accepts and returns hashes in display order, converting
internally for the cryptographic operations.

References
----------
    Nakamoto 2008, §7 (Reclaiming disk space) + §8 (SPV)
    Merkle 1980 — Protocols for public key cryptosystems
    Bitcoin Core: src/consensus/merkle.cpp (note: CVE-2012-2459 duplicate-tx pitfall)
"""

import hashlib
import math

import plotly.graph_objects as go
import requests
import streamlit as st

from api.blockchain_client import get_block, get_latest_block_hash
from api.ui import MONO, PALETTE, section

# ── Byte-order helpers ─────────────────────────────────────────────────────

def _to_internal(display_hex: str) -> bytes:
    return bytes.fromhex(display_hex)[::-1]


def _to_display(internal_bytes: bytes) -> str:
    return internal_bytes[::-1].hex()


# ── Cryptographic primitive ────────────────────────────────────────────────

def sha256d(data: bytes) -> bytes:
    """Bitcoin's double SHA-256."""
    return hashlib.sha256(hashlib.sha256(data).digest()).digest()


# ── Merkle tree ────────────────────────────────────────────────────────────

def build_merkle_tree(txids: list[str]) -> list[list[str]]:
    """Return all levels of the Merkle tree, each in display order.

    On odd-sized levels the last element is duplicated (Bitcoin rule —
    this is the source of CVE-2012-2459, which we do not exploit here).
    """
    level = [_to_internal(txid) for txid in txids]
    tree = [[_to_display(t) for t in level]]

    while len(level) > 1:
        if len(level) % 2 == 1:
            level.append(level[-1])
        level = [sha256d(level[i] + level[i + 1])
                 for i in range(0, len(level), 2)]
        tree.append([_to_display(t) for t in level])

    return tree


def merkle_proof(txids: list[str], tx_index: int) -> list[dict]:
    """Generate the proof path for the transaction at `tx_index`."""
    level = [_to_internal(txid) for txid in txids]
    idx = tx_index
    steps = []

    while len(level) > 1:
        if len(level) % 2 == 1:
            level.append(level[-1])
        sibling_idx = idx ^ 1
        sibling = level[sibling_idx]

        if idx % 2 == 0:                        # we are on the left
            combined = level[idx] + sibling
            position = "right"                  # sibling is on our right
        else:
            combined = sibling + level[idx]
            position = "left"

        parent = sha256d(combined)
        steps.append({
            "sibling_hash": _to_display(sibling),
            "position":     position,
            "result":       _to_display(parent),
        })

        level = [sha256d(level[i] + level[i + 1])
                 for i in range(0, len(level), 2)]
        idx //= 2

    return steps


def verify_merkle_proof(tx_hash: str, steps: list[dict],
                        merkle_root: str) -> bool:
    """Re-walk the proof and compare with the on-chain Merkle root."""
    current = _to_internal(tx_hash)
    for step in steps:
        sibling = _to_internal(step["sibling_hash"])
        if step["position"] == "right":
            current = sha256d(current + sibling)
        else:
            current = sha256d(sibling + current)
    return _to_display(current) == merkle_root


# ── API helper ─────────────────────────────────────────────────────────────

@st.cache_data(ttl=120, show_spinner=False)
def _fetch_block_txids(block_hash: str) -> tuple[dict, list[str]]:
    block = get_block(block_hash)
    resp = requests.get(
        f"https://mempool.space/api/block/{block_hash}/txids", timeout=15
    )
    resp.raise_for_status()
    return block, resp.json()


# ── Tree visualization ─────────────────────────────────────────────────────

def _proof_indices(n_leaves: int, leaf_idx: int) -> list[tuple[int, int]]:
    """Return the (level, idx) pairs that lie on the proof path.

    The proof at each level is the sibling of the running node — those
    are the highlighted nodes.
    """
    indices = []
    cur = leaf_idx
    cur_size = n_leaves
    level = 0
    while cur_size > 1:
        if cur_size % 2 == 1:
            cur_size += 1
        sibling = cur ^ 1
        indices.append((level, sibling))
        cur //= 2
        cur_size //= 2
        level += 1
    return indices


def render_merkle_tree(tree: list[list[str]], leaf_idx: int) -> go.Figure:
    """Render a Merkle tree highlighting the proof path for leaf_idx."""
    n_leaves = len(tree[0])
    height = len(tree)
    proof_set = set(_proof_indices(n_leaves, leaf_idx))

    # Trace the path of the running node up to the root
    running = []
    cur = leaf_idx
    for lvl in range(height):
        running.append((lvl, cur))
        cur //= 2
    running_set = set(running)

    fig = go.Figure()
    edge_x, edge_y = [], []
    nodes_x, nodes_y, nodes_color, nodes_text = [], [], [], []
    width = 1.0  # normalised x-range

    # Compute x-positions level by level (root at top)
    for lvl_i, lvl in enumerate(tree):
        n = len(lvl)
        if n == 1:
            xs = [0.5]
        else:
            xs = [(i + 0.5) / n for i in range(n)]
        y = lvl_i  # 0 = leaves, top = root
        for i, x in enumerate(xs):
            nodes_x.append(x)
            nodes_y.append(y)
            if (lvl_i, i) in running_set:
                nodes_color.append(PALETTE["accent"])
            elif (lvl_i, i) in proof_set:
                nodes_color.append(PALETTE["info"])
            else:
                nodes_color.append(PALETTE["border"])
            short = lvl[i][:6] + "…" + lvl[i][-4:]
            nodes_text.append(short)

    # Edges parent → children
    for lvl_i in range(1, len(tree)):
        n_parent = len(tree[lvl_i])
        n_child = len(tree[lvl_i - 1])
        for p in range(n_parent):
            xp = (p + 0.5) / n_parent if n_parent > 1 else 0.5
            for c in (2 * p, 2 * p + 1):
                if c >= n_child:
                    continue
                xc = (c + 0.5) / n_child if n_child > 1 else 0.5
                edge_x += [xc, xp, None]
                edge_y += [lvl_i - 1, lvl_i, None]

    fig.add_trace(go.Scatter(
        x=edge_x, y=edge_y, mode="lines",
        line=dict(color="rgba(125,133,144,0.30)", width=1),
        hoverinfo="skip", showlegend=False,
    ))
    fig.add_trace(go.Scatter(
        x=nodes_x, y=nodes_y, mode="markers",
        marker=dict(color=nodes_color, size=14,
                    line=dict(color=PALETTE["bg"], width=1)),
        text=nodes_text,
        hovertemplate="%{text}<extra></extra>",
        showlegend=False,
    ))

    fig.update_layout(
        height=max(260, 60 * (height + 1)),
        margin=dict(l=10, r=10, t=10, b=10),
        xaxis=dict(visible=False, range=[-0.05, 1.05]),
        yaxis=dict(visible=False, range=[-0.5, height - 0.5]),
        plot_bgcolor=PALETTE["panel"],
        paper_bgcolor=PALETTE["panel"],
    )
    return fig


# ── Render ─────────────────────────────────────────────────────────────────

def render() -> None:
    from api.ui import PALETTE, module_hero
    module_hero(
        "M5", "Merkle Proof Verifier",
        "SHA-256² tree rebuild · log₂N path verification · CVE-2012-2459 check",
        PALETTE["cyan"],
    )
    section("Merkle proof · transaction inclusion verification",
            kicker="m5 · merkle proof verifier")

    st.markdown(
        f"<div style='font-family:{MONO}; font-size:0.82rem; color:#7d8590; "
        f"line-height:1.6;'>"
        f"a Merkle root commits to N transactions in 32 bytes; SPV verifies "
        f"any one of them with only <code>⌈log₂ N⌉</code> extra hashes."
        f"</div>",
        unsafe_allow_html=True,
    )

    col_a, col_b = st.columns([4, 1])
    with col_a:
        block_hash_input = st.text_input(
            "Block hash (empty → tip)",
            placeholder="00000000000000000…",
            key="m5_hash",
            label_visibility="collapsed",
        )
    with col_b:
        load = st.button("↓ load block", key="m5_load", type="primary")

    auto = "m5_loaded" not in st.session_state
    if not (load or auto):
        st.info("paste a block hash or click ↓ to load the latest block.")
        return

    st.session_state["m5_loaded"] = True

    target_hash = block_hash_input.strip() or get_latest_block_hash()

    with st.spinner("fetching block and txids …"):
        try:
            block, txids = _fetch_block_txids(target_hash)
        except Exception as exc:
            st.error(f"API error: {exc}")
            return

    tx_count = len(txids)
    merkle_root = block.get("merkle_root", "")
    tree_depth = math.ceil(math.log2(tx_count)) if tx_count > 1 else 1

    # ── KPI strip ──────────────────────────────────────────────────────
    section("Block summary", kicker="merkle parameters")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Height", f"{block.get('height', 0):,}")
    c2.metric("Transactions  N", f"{tx_count:,}")
    c3.metric("Tree depth", f"{tree_depth}")
    c4.metric("Proof size", f"{tree_depth} × 32 B  ≈  {tree_depth * 32} B")

    st.markdown(
        f"<div style='font-family:{MONO}; font-size:0.78rem; color:#7d8590; "
        f"margin-top:0.6rem; margin-bottom:0.2rem;'>"
        f"merkle root from block header (API)</div>",
        unsafe_allow_html=True,
    )
    st.code(merkle_root, language=None)

    # ── Build tree locally ─────────────────────────────────────────────
    section("Local Merkle tree", kicker="step 1 · rebuild from txids")
    with st.spinner("building tree …"):
        tree = build_merkle_tree(txids)

    computed_root = tree[-1][0]
    if computed_root == merkle_root:
        st.markdown(
            f"<div style='font-family:{MONO}; font-size:0.85rem; color:#3fb950; "
            f"background:#161b22; border:1px solid #30363d; "
            f"border-left:3px solid #3fb950; padding:0.6rem 0.9rem; "
            f"border-radius:4px;'>"
            f"locally computed root matches header · "
            f"{len(tree)} levels · {tx_count} leaves"
            f"</div>",
            unsafe_allow_html=True,
        )
    else:
        st.error(f"root mismatch · computed {computed_root}\n"
                 f"expected {merkle_root}")

    # ── Pick a tx ──────────────────────────────────────────────────────
    section("Transaction inclusion proof", kicker="step 2 · prove & verify")

    col_idx, col_btn = st.columns([3, 1])
    with col_idx:
        tx_index = st.number_input(
            f"transaction index  (0 = coinbase, max {tx_count - 1})",
            min_value=0, max_value=max(0, tx_count - 1),
            value=0, step=1, key="m5_txidx",
        )
    with col_btn:
        st.write("")
        prove = st.button("▶ prove & verify", key="m5_prove", type="primary")

    if prove or "m5_proved" in st.session_state:
        st.session_state["m5_proved"] = True
        tx_hash = txids[int(tx_index)]
        steps = merkle_proof(txids, int(tx_index))
        ok = verify_merkle_proof(tx_hash, steps, merkle_root)

        st.markdown(
            f"<div style='font-family:{MONO}; font-size:0.78rem; color:#7d8590; "
            f"margin-bottom:0.2rem;'>txid (display order)</div>",
            unsafe_allow_html=True,
        )
        st.code(tx_hash, language=None)

        # Tree visualization
        section("Tree topology", kicker="orange = path · blue = sibling proofs")
        if tx_count <= 256:
            fig = render_merkle_tree(tree, int(tx_index))
            st.plotly_chart(fig, use_container_width=True,
                            config={"displayModeBar": False})
        else:
            st.caption(f"tree has {tx_count} leaves — visualisation skipped "
                       f"(rendered when N ≤ 256).")

        # Step-by-step computation
        section("Proof walk · SHA-256² at each level",
                kicker=f"{len(steps)} concatenations")
        running = tx_hash
        for i, step in enumerate(steps):
            with st.container():
                st.markdown(
                    f"<div style='font-family:{MONO}; font-size:0.78rem; "
                    f"color:#7d8590; margin-bottom:0.2rem;'>"
                    f"<span style='color:#e6edf3;'>step {i + 1:>2d}</span>  "
                    f"sibling on the <span style='color:#58a6ff;'>{step['position']}</span>  "
                    f"·  combine and SHA-256²</div>",
                    unsafe_allow_html=True,
                )
                cL, cR = st.columns(2)
                with cL:
                    st.markdown(
                        f"<div style='font-family:{MONO}; font-size:0.72rem; "
                        f"color:#7d8590;'>sibling</div>",
                        unsafe_allow_html=True,
                    )
                    st.code(step["sibling_hash"], language=None)
                with cR:
                    st.markdown(
                        f"<div style='font-family:{MONO}; font-size:0.72rem; "
                        f"color:#7d8590;'>parent  →  next iteration</div>",
                        unsafe_allow_html=True,
                    )
                    st.code(step["result"], language=None)
                running = step["result"]

        if ok:
            st.markdown(
                f"<div style='font-family:{MONO}; font-size:0.85rem; color:#3fb950; "
                f"background:#161b22; border:1px solid #30363d; "
                f"border-left:3px solid #3fb950; padding:0.7rem 0.95rem; "
                f"border-radius:4px; margin-top:0.6rem;'>"
                f"<strong>VERIFIED.</strong>  Transaction is committed in block "
                f"{block.get('height')} via {len(steps)} hashes "
                f"(out of {tx_count} txs · "
                f"{tx_count / max(1, len(steps)):.0f}× compression)."
                f"</div>",
                unsafe_allow_html=True,
            )
        else:
            st.error("proof did NOT match the on-chain merkle root.")

        with st.expander("Theory · why SPV is enough for light clients"):
            st.markdown(
                f"""
                **SPV (Simplified Payment Verification, Nakamoto §8).**
                A node that downloads only the 80-byte block headers can
                still verify *inclusion* of any transaction by requesting
                its Merkle proof.

                For this block:

                - full client storage  =  **{tx_count} txids × 32 B** =
                  **{tx_count * 32} B** of merkle data
                - SPV client storage  =  **80 B header** + **{len(steps)} × 32 B**
                  proof  =  **{80 + len(steps) * 32} B**
                - **{(tx_count * 32) / max(1, 80 + len(steps) * 32):.0f}×
                  reduction** for the same security claim *(included in
                  some block of the heaviest chain)*.

                **What SPV does NOT verify.**

                - That the transaction is well-formed (signatures, scripts,
                  fees) — that is full-node territory.
                - Double-spends — only the assumption *"the heaviest chain
                  is honest"* prevents them, not the Merkle proof itself.

                **Pitfall (CVE-2012-2459).** The Bitcoin Merkle rule
                duplicates the last hash on odd-sized levels. A malicious
                miner could craft a block whose tree contains two
                identical proofs for distinct transactions; full nodes
                detect this by checking transaction uniqueness, but a
                naïve SPV client wouldn't. We replicate the duplication
                rule for compatibility but do not exploit it.
                """
            )
