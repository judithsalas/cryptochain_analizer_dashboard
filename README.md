# CryptoChain Analyzer

**Engineering-grade Python dashboard for live Bitcoin cryptographic metrics.**

Reproduces the canonical Bitcoin Core consensus checks — SHA-256² Proof of Work, compact target encoding, Merkle proof verification — in **pure Python** (`hashlib`, no crypto libraries), then layers on an anomaly detector, an empirical Strict Avalanche Criterion test on the live block header, and a Monte Carlo attack simulator that cross-validates Nakamoto §11 against the Eyal & Sirer selfish-mining model.

All data is fetched live from the public [Mempool.space](https://mempool.space/docs/api/rest) API — nothing is hardcoded.

🔗 **[Live demo](https://sztqi3ueb8czfxnrt2xyty.streamlit.app/)**

![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)
![Streamlit](https://img.shields.io/badge/Streamlit-app-FF4B4B?logo=streamlit&logoColor=white)
![Tests](https://img.shields.io/badge/tests-36%20passing-success)
![License](https://img.shields.io/badge/license-MIT-blue)

---

## Why I built this

I wanted to see how much of Bitcoin's consensus layer could be rebuilt and stress-tested from scratch, without leaning on any blockchain library — decoding raw 80-byte headers, recomputing Proof of Work locally, verifying Merkle proofs, and then quantifying the security assumptions (51% cost, double-spend probability, selfish mining) with my own statistical and Monte Carlo tooling.

## Highlights

- **Pure-Python consensus checks** — `bits → target` decoding, SHA-256² PoW and Merkle proofs recomputed locally and validated against the live chain.
- **AI anomaly detection** — Exponential inter-block-time model fitted by MLE, KS goodness-of-fit, and a synthetic-injection benchmark reporting Precision / Recall / F1 / ROC AUC on labelled outliers.
- **Cryptographic property testing** — an empirical Strict Avalanche Criterion lab that flips single bits in the live header and tests the output distribution against Bin(256, ½).
- **Attack modelling** — vectorised Monte Carlo double-spend simulation validated within ±3σ of the Nakamoto §11 closed form, plus the Eyal & Sirer selfish-mining revenue curves.
- **36 unit tests**, Dockerised for one-click reproducibility.

## Features

| Module | What it does |
|---|---|
| **Executive Overview** | Aggregates four normalised signals into a single 0–100 Security Score with explicit weights; inter-block-time and hashrate sparklines; mini-mosaic of the last 6 blocks. |
| **Proof of Work Monitor** | Decodes `bits → target`, renders the 256-bit threshold as a bit-bar, derives implied hashrate, runs Kolmogorov–Smirnov vs Exp(μ̂) with Q-Q, plus a 3D nonce-space hunt and a χ²/KS uniformity test of nonces (ASIC-fingerprint diagnostic). |
| **Block Header Analyzer** | Parses the 80-byte header (little-endian, hash-byte-order corrections), renders a coloured hexdump per field, recomputes SHA-256² locally, and embeds an **Avalanche Lab**: N random single-bit flips tested against Bin(256, ½) with χ² (Webster & Tavares, 1985). |
| **Difficulty History** | Difficulty + implied hashrate on a dual axis with halving markers (2012–2024), block-time ratios, rolling difficulty volatility, and an ARIMA(1,1,1) forecaster on `log10(D)` with a 95% prediction band. |
| **AI Anomaly Detector** | Fits an Exponential by MLE, flags blocks whose survival p-value falls below α, reports CV / KS-D / KS p-value with histogram, Q-Q and ECDF diagnostics, and benchmarks P / R / F1 / ROC AUC on synthetic outliers (Chandola et al., 2009). |
| **Merkle Proof Verifier** | Rebuilds the Merkle tree from `txids`, generates and verifies a proof for any chosen transaction, and visualises the path with sibling proofs and a tamper test. |
| **Security Score** | Computes the OPEX floor of one hour of majority hashrate from live hashrate, electricity price and ASIC efficiency, then plots Nakamoto §11 double-spend probability vs confirmations for a grid of attacker shares. |
| **Attack Lab** | (A) vectorised Monte Carlo double-spend validated against the §11 closed form (z-score reported); (B) reorg-depth survival curve from a random-walk simulator; (C) Eyal & Sirer selfish-mining revenue share `R(q, γ)` with multi-γ curves. |

## Tech stack

`Python` · `Streamlit` · `Plotly` · `NumPy` · `SciPy` (`scipy.stats`) · `statsmodels` (ARIMA) · `hashlib` · `pytest` · `Docker`

---

## Running locally

```bash
make install                # pip install -r requirements.txt
make run                    # streamlit run app.py  →  http://localhost:8501
```

The dashboard auto-refreshes every 60 s (configurable from the sidebar).

### Tests

```bash
make test                   # python -m pytest tests/ -v
```

Expected: **36 passed in ~2 s**. Coverage includes `bits → target` round-trips, Merkle build/proof/tamper, Nakamoto §11 against published paper values, MC ↔ closed-form agreement within ±3σ, and the Eyal & Sirer threshold conditions.

### Docker (one-click reproducibility)

```bash
make docker-build
make docker-run             # http://localhost:8501
# or:
docker compose up --build
```

---

## Project structure

```text
cryptochain-analyzer/
├── app.py                           # Streamlit entry + tabs
├── api/
│   ├── blockchain_client.py         # Mempool.space wrapper (10–15 s timeouts, graceful errors)
│   └── ui.py                        # Plotly theme + CSS helpers
├── assets/
│   └── style.css                    # GitHub-dark engineering theme
├── modules/
│   ├── m0_overview.py               # Executive overview + Security Score
│   ├── m1_pow_monitor.py            # PoW + 3D nonce hunt
│   ├── m2_block_header.py           # Header parser + local PoW
│   ├── m2_avalanche.py              # Avalanche Lab (SAC)
│   ├── m3_difficulty_history.py     # Retarget + halvings + ARIMA
│   ├── m4_ai_component.py           # Anomaly detector + F1/AUC
│   ├── m5_merkle_verifier.py        # Merkle proof
│   ├── m6_security_score.py         # 51% attack + Nakamoto §11
│   └── m7_attack_lab.py             # Monte Carlo attack lab
├── tests/
│   ├── test_pow.py
│   ├── test_merkle.py
│   └── test_attack_models.py
├── requirements.txt
├── pyproject.toml                   # ruff + black + pytest config
├── Makefile
├── Dockerfile
└── docker-compose.yml
```

---

## Cryptographic content

| Module | Theory used | Verified locally |
|---|---|---|
| Overview | Aggregate `tanh(·)` scoring + KS index + Nakamoto §11 | Score decomposition |
| PoW Monitor | Compact `bits` encoding · Poisson process · uniform-nonce hypothesis | Target threshold, leading-zero count, KS, nonce χ² + KS |
| Header Analyzer | 80-byte header, little-endian fields, SHA-256² consensus rule, Strict Avalanche Criterion (Webster & Tavares, 1985) | Full PoW check via `hashlib`; single-bit flips vs Bin(256, ½) |
| Difficulty History | Retarget formula (BIP, capped ×4 / ÷4); ARIMA on log-difficulty | Block-time ratio, implied hashrate, ARIMA(1,1,1) + 95% PI |
| AI Detector | Max-entropy property of Exp(λ), KS goodness-of-fit, synthetic-injection benchmark (Chandola et al., 2009) | μ̂, σ/μ, KS-D, p-value, P/R/F1/ROC AUC |
| Merkle Verifier | Binary Merkle commitments, SHA-256², SPV (Nakamoto §8) | Full tree rebuild + proof + tamper test |
| Security Score | Attacker-hashrate cost · Nakamoto §11 reorg model | OPEX in USD/h, P(double-spend) for k ∈ [1, 24] |
| Attack Lab | Monte Carlo random walk; Eyal & Sirer (2014) closed form `R(q, γ)` | MC ↔ §11 within ±3σ; selfish-mining threshold |

## API

Single source: [`mempool.space/api`](https://mempool.space/docs/api/rest) (no registration). Endpoints used:

- `/blocks/tip/hash` · `/blocks/tip/height`
- `/block/{hash}` · `/block/{hash}/header` · `/block/{hash}/txids`
- `/v1/blocks/{height}` (paged 10 at a time)
- `/v1/difficulty-adjustment`
- `/v1/mining/hashrate/{period}`

Each endpoint is wrapped with a 10–15 s timeout; HTTP errors are surfaced in the status bar instead of crashing the app.

## References

- Nakamoto, S. (2008). *Bitcoin: A Peer-to-Peer Electronic Cash System.* — §8 SPV, §11 attack model.
- Antonopoulos, A. (2017). *Mastering Bitcoin*, 2nd ed., O'Reilly. — chs. 7, 9, 10.
- Rosenfeld, M. (2014). *Analysis of hashrate-based double-spending.* arXiv:1402.2009.
- Webster, A. F. & Tavares, S. E. (1986). *On the design of S-boxes.* In *Advances in Cryptology — CRYPTO '85*, pp. 523–534.
- Chandola, V., Banerjee, A. & Kumar, V. (2009). *Anomaly detection: A survey.* *ACM Computing Surveys* 41(3).
- Eyal, I. & Sirer, E. G. (2014). *Majority is not enough: Bitcoin mining is vulnerable.* In *Financial Cryptography 2014*.
- Cambridge Centre for Alternative Finance. *Cambridge Bitcoin Electricity Consumption Index.*

---

## Author

**Judith Salas** — GitHub [`judithsalas`](https://github.com/judithsalas)

## License

MIT
