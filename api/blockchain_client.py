"""
Blockchain API client — Mempool.space

Provides helper functions to fetch Bitcoin blockchain data
from the Mempool.space public API (no API key required).
Docs: https://mempool.space/docs/api/rest
"""

import requests

BASE_URL = "https://mempool.space/api"


def get_latest_block_hash() -> str:
    """Return the hash of the latest block tip."""
    response = requests.get(f"{BASE_URL}/blocks/tip/hash", timeout=10)
    response.raise_for_status()
    return response.text.strip()


def get_latest_block_height() -> int:
    """Return the height of the latest block tip."""
    response = requests.get(f"{BASE_URL}/blocks/tip/height", timeout=10)
    response.raise_for_status()
    return int(response.text.strip())


def get_block(block_hash: str) -> dict:
    """Return full details for a block identified by block_hash."""
    response = requests.get(f"{BASE_URL}/block/{block_hash}", timeout=10)
    response.raise_for_status()
    return response.json()


def get_block_header_hex(block_hash: str) -> str:
    """Return the raw 80-byte block header as a hex string."""
    response = requests.get(f"{BASE_URL}/block/{block_hash}/header", timeout=10)
    response.raise_for_status()
    return response.text.strip()


def get_recent_blocks(n: int = 50) -> list[dict]:
    """
    Return the last *n* blocks (most recent first).
    Mempool.space returns 10 blocks per page, so we paginate if needed.
    """
    blocks = []
    latest_height = get_latest_block_height()

    while len(blocks) < n:
        start_height = latest_height - len(blocks)
        response = requests.get(f"{BASE_URL}/v1/blocks/{start_height}", timeout=10)
        response.raise_for_status()
        page = response.json()
        if not page:
            break
        blocks.extend(page)

    return blocks[:n]


def get_difficulty_adjustment() -> dict:
    """
    Return info about the current difficulty adjustment period.
    Fields: progressPercent, difficultyChange, estimatedRetargetDate,
            remainingBlocks, remainingTime, expectedBlocks, etc.
    """
    response = requests.get(f"{BASE_URL}/v1/difficulty-adjustment", timeout=10)
    response.raise_for_status()
    return response.json()


def get_hashrate_history(period: str = "1y") -> dict:
    """
    Return historical hashrate data.
    period options: '1m', '3m', '6m', '1y', '2y', '3y', 'all'
    Returns dict with keys: hashrates, difficulty, currentHashrate, currentDifficulty
    """
    response = requests.get(f"{BASE_URL}/v1/mining/hashrate/{period}", timeout=15)
    response.raise_for_status()
    return response.json()


def get_latest_block() -> dict:
    """
    Return the key fields of the latest Bitcoin block:
    height, hash, difficulty, nonce, and transaction count.
    """
    block_hash = get_latest_block_hash()
    block = get_block(block_hash)
    return {
        "height":     block.get("height"),
        "hash":       block.get("id"),
        "difficulty": block.get("difficulty"),
        "nonce":      block.get("nonce"),
        "tx_count":   block.get("tx_count"),
        "bits":       block.get("bits"),
        "timestamp":  block.get("timestamp"),
    }


if __name__ == "__main__":
    # Quick sanity check — run with: python -m api.blockchain_client
    import datetime
    data = get_latest_block()
    print("=== Latest Bitcoin Block ===")
    print(f"Height:      {data['height']}")
    print(f"Hash:        {data['hash']}")
    print(f"Difficulty:  {data['difficulty']:,.0f}")
    print(f"Nonce:       {data['nonce']}")
    print(f"Tx count:    {data['tx_count']}")
    print(f"Bits:        0x{data['bits']:08x}")
    ts = datetime.datetime.utcfromtimestamp(data["timestamp"]).strftime("%Y-%m-%d %H:%M:%S UTC")
    print(f"Timestamp:   {ts}")
