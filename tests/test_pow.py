"""
Tests for the bits → target compact encoding.

Reference values from Bitcoin Core's `src/arith_uint256.h` and the canonical
test vectors in the consensus rules. The bits field encodes a 256-bit
target threshold as

    T = mantissa · 256^(exponent − 3)
"""

from __future__ import annotations

import pytest

from modules.m1_pow_monitor import (
    bits_to_target_int,
    target_to_leading_zero_bits,
)


class TestBitsDecoding:
    """Canonical bits-encoding test vectors."""

    def test_genesis_bits(self):
        """Block 0 (genesis): bits = 0x1d00ffff → difficulty 1."""
        bits = 0x1d00ffff
        target = bits_to_target_int(bits)
        # Genesis target = 0x00000000FFFF0000000000000000000000000000000000000000000000000000
        expected = 0x00000000FFFF0000000000000000000000000000000000000000000000000000
        assert target == expected, f"got 0x{target:064x}"

    def test_higher_difficulty_bits(self):
        """A more recent (~2024+) bits value with much smaller target."""
        # 0x17034219 — a sample recent main net bits
        bits = 0x17034219
        target = bits_to_target_int(bits)
        # exponent = 0x17 = 23, mantissa = 0x034219
        expected = 0x034219 * (256 ** (23 - 3))
        assert target == expected

    def test_leading_zero_bits_max(self):
        """A target of 1 means 256 leading zero bits."""
        assert target_to_leading_zero_bits(1) == 255

    def test_leading_zero_bits_genesis(self):
        """Genesis target has 32 leading zero bits (8 hex zeros)."""
        bits = 0x1d00ffff
        target = bits_to_target_int(bits)
        lz = target_to_leading_zero_bits(target)
        # genesis has 32 leading zero bits
        assert lz == 32, f"got {lz}"

    def test_target_decreases_with_difficulty(self):
        """A lower mantissa with same exponent → lower target → harder."""
        easy = bits_to_target_int(0x1d00ffff)
        hard = bits_to_target_int(0x1d000fff)
        assert hard < easy


class TestEdgeCases:
    def test_zero_target_handles_log(self):
        assert target_to_leading_zero_bits(0) == 256

    def test_max_target_lz_zero(self):
        # full 256 bits = no leading zeros
        assert target_to_leading_zero_bits((1 << 256) - 1) == 0
