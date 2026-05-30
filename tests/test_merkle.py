"""
Merkle tree tests.

We test the SHA-256d Merkle construction against:
  1. The single-leaf trivial case (root == leaf).
  2. A two-leaf case computed by hand.
  3. The Bitcoin odd-leaf duplication rule (CVE-2012-2459 pitfall).
  4. Proof verification round-trip on an arbitrary leaf.
"""

from __future__ import annotations

import hashlib

import pytest

from modules.m5_merkle_verifier import (
    _to_display,
    _to_internal,
    build_merkle_tree,
    merkle_proof,
    sha256d,
    verify_merkle_proof,
)


def _display_sha256d(left_disp: str, right_disp: str) -> str:
    """Helper: concat two display-order hashes in internal order, sha256d, return display."""
    return _to_display(sha256d(_to_internal(left_disp) + _to_internal(right_disp)))


class TestMerkleTree:
    def test_single_leaf(self):
        """Tree with one leaf is just that leaf — no hashing."""
        tx = "00" * 32
        tree = build_merkle_tree([tx])
        assert tree == [[tx]]

    def test_two_leaves_known(self):
        """Hand-computed two-leaf Merkle root."""
        a = "11" * 32
        b = "22" * 32
        tree = build_merkle_tree([a, b])
        expected_root = _display_sha256d(a, b)
        assert tree[-1][0] == expected_root

    def test_three_leaves_duplicates_last(self):
        """Bitcoin rule: odd-sized level duplicates the last entry."""
        a, b, c = "aa" * 32, "bb" * 32, "cc" * 32
        tree = build_merkle_tree([a, b, c])
        # level 1 should be [hash(a|b), hash(c|c)]
        h_ab = _display_sha256d(a, b)
        h_cc = _display_sha256d(c, c)
        assert tree[1] == [h_ab, h_cc]
        # level 2 should be [hash(h_ab|h_cc)]
        h_root = _display_sha256d(h_ab, h_cc)
        assert tree[-1][0] == h_root

    def test_proof_verifies(self):
        """Generate and verify a proof for a leaf in a 4-leaf tree."""
        leaves = [f"{i:064d}" for i in range(4)]
        tree = build_merkle_tree(leaves)
        root = tree[-1][0]
        for i, leaf in enumerate(leaves):
            proof = merkle_proof(leaves, i)
            assert verify_merkle_proof(leaf, proof, root), \
                f"proof failed for leaf {i}"

    def test_tampered_proof_fails(self):
        """Flipping one bit in a sibling hash must break verification."""
        leaves = [f"{i:064d}" for i in range(8)]
        tree = build_merkle_tree(leaves)
        root = tree[-1][0]
        proof = merkle_proof(leaves, 3)

        # Tamper: flip a bit in the first sibling hash
        sib = proof[0]["sibling_hash"]
        sib_int = int(sib, 16) ^ 1                # flip lowest bit
        proof[0]["sibling_hash"] = f"{sib_int:064x}"

        assert not verify_merkle_proof(leaves[3], proof, root)

    def test_proof_length_log2(self):
        """Proof size is ceil(log2(N)) hashes."""
        import math
        for n in (2, 4, 8, 16, 100, 1000):
            leaves = [f"{i:064d}" for i in range(n)]
            proof = merkle_proof(leaves, 0)
            expected_levels = math.ceil(math.log2(n))
            assert len(proof) == expected_levels, \
                f"n={n}: got {len(proof)} expected {expected_levels}"
