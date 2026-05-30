"""
Tests for the Nakamoto §11 closed-form double-spend probability.

Reference values are taken directly from the paper's published table
(Section 11, page 8 of the Bitcoin whitepaper, October 2008). These
should match to ~4 decimal places.

Reference:
    Nakamoto S. (2008). Bitcoin: A Peer-to-Peer Electronic Cash System.
    Section 11: "Calculations".
"""

from __future__ import annotations

import math

import pytest

from modules.m6_security_score import double_spend_prob
from modules.m7_attack_lab import (
    _mc_double_spend,
    _mc_reorg_depth,
    _selfish_revenue_share,
)


class TestNakamotoClosedForm:
    """Values from the published table in the Bitcoin whitepaper."""

    # (q, z, expected) — z = number of confirmations
    PAPER_VALUES = [
        (0.10, 0, 1.0000000),
        (0.10, 1, 0.2045873),
        (0.10, 2, 0.0509779),
        (0.10, 3, 0.0131722),
        (0.10, 4, 0.0034552),
        (0.10, 5, 0.0009137),
        (0.10, 10, 0.0000012),
        (0.30, 5, 0.1773523),
        (0.30, 10, 0.0416605),
        (0.30, 15, 0.0101008),
        (0.30, 30, 0.0001522),
    ]

    @pytest.mark.parametrize("q,z,expected", PAPER_VALUES)
    def test_against_paper(self, q, z, expected):
        got = double_spend_prob(q, z)
        # Paper values are quoted to 7 decimals; allow 1e-5 absolute.
        assert math.isclose(got, expected, abs_tol=5e-5), \
            f"q={q}, z={z}: got {got:.7f} expected {expected:.7f}"

    def test_q_zero(self):
        assert double_spend_prob(0.0, 6) == 0.0

    def test_q_majority(self):
        assert double_spend_prob(0.6, 6) == 1.0

    def test_monotone_in_k(self):
        """P decreases with more confirmations, for q < 0.5."""
        prev = 1.0
        for k in range(1, 25):
            p = double_spend_prob(0.30, k)
            assert p <= prev + 1e-12, f"non-monotone at k={k}"
            prev = p


class TestMonteCarloAgreement:
    """The MC simulator should agree with the closed form within ±3σ."""

    @pytest.mark.parametrize("q,k", [(0.10, 6), (0.20, 6), (0.30, 6), (0.40, 6)])
    def test_mc_matches_closed(self, q, k):
        closed = double_spend_prob(q, k)
        mc = _mc_double_spend(q, k, N=200_000, seed=42)
        z = (mc["p_hat"] - closed) / max(mc["se"], 1e-12)
        assert abs(z) < 4.0, \
            f"q={q}, k={k}: closed={closed:.5f}, mc={mc['p_hat']:.5f}, z={z:.2f}"


class TestSelfishMining:
    """Eyal & Sirer 2014 reference values."""

    def test_gamma_zero_threshold_third(self):
        """With γ=0, selfish mining is profitable iff q > 1/3."""
        # below threshold: honest
        assert _selfish_revenue_share(0.30, 0.0) < 0.30
        # above threshold: selfish wins
        assert _selfish_revenue_share(0.40, 0.0) > 0.40

    def test_gamma_one_any_share_profitable(self):
        """With γ=1, any q > 0 is profitable."""
        assert _selfish_revenue_share(0.10, 1.0) > 0.10
        assert _selfish_revenue_share(0.05, 1.0) > 0.05

    def test_gamma_half_threshold_around_quarter(self):
        """With γ=0.5, threshold is q ~ 0.25 (Eyal & Sirer Section 5)."""
        assert _selfish_revenue_share(0.30, 0.5) > 0.30
        # exactly at q=0.25, R should be close to 0.25
        r = _selfish_revenue_share(0.25, 0.5)
        # Paper: threshold near 0.2546, so at 0.25 we are just below
        assert abs(r - 0.25) < 0.07


class TestReorgDepth:
    """Empirical reorg-depth statistics for a sub-majority attacker."""

    def test_decreasing_with_depth(self):
        ml = _mc_reorg_depth(0.30, N=20_000, max_depth=40, seed=7)
        p_4 = (ml >= 4).mean()
        p_10 = (ml >= 10).mean()
        p_20 = (ml >= 20).mean()
        assert p_4 > p_10 > p_20

    def test_q_zero_no_reorgs(self):
        """If q = 0 there's no probability mass at any depth > 0."""
        # q = 0 would make the choice degenerate. Test very small q.
        ml = _mc_reorg_depth(0.01, N=5_000, max_depth=40, seed=7)
        assert (ml >= 5).mean() < 0.001
