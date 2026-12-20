# Full-HTML Real Live Web Benchmark Summary (N=50 EN / ZH / JA Queries)

## Live HTTP Crawl & Deep Audit Telemetry

- **Live Searches Executed**: 96 real web searches (50 Baseline + 46 triggered Upstream Hops; 4 queries satisfied in 0 extra hops).
- **Real Live URLs Fetched via `scripts/fetch_clean.py`**: **713 unique URLs** → **424 full HTML pages** (2,421,467 extracted chars, 3,440 outbound links, 304 publication dates) + **88 official PDFs** + 49 HTTP 4xx/5xx blocks + 140 timeouts + 15 JS-empty SPAs.
- **Full-HTML Deep Audit Detections (`scripts/verify_sources.py`)**:
  - **Origin Collapse**: **60** real duplicate/derived clusters found, collapsing **135** redundant live pages (including **40** cross-domain citation/attribution collapses).
  - **GEO / Affiliate / Poisoning**: **41** live pages flagged as medium/high risk (**13** high, **28** medium; including real `?tag=` / `amzn.to` / `valuecommerce.com` affiliate HTML links, listicle bait, and superlative spam), **50** high commercial conflict, **45** `uncertain_creator`.
  - **Temporal Staleness & Survivorship-Bias Guards**: **87** stale live pages flagged across **35/50** queries; paywall/PDF/fetch-failure survivorship-bias alerts triggered on **32/50** queries.

## Overall: Live Baseline vs. `upstream-verify-skill` (Full-HTML Audited)

| Metric | Live Baseline (Standard Search) | `upstream-verify-skill` | Delta |
| :--- | :---: | :---: | :---: |
| **Tier-1 Official Source Share** | 15.2% | **77.4%** | **+62.2 pp** |
| **Tier-1/2 Primary Source Share** | 16.5% | **82.1%** | **+65.6 pp** |
| **Queries Backed by ≥1 Tier-1 Official Source** | 54.0% (27/50) | **86.0% (43/50)** | **+32.0 pp** |
| **Effective Source Independence** (post full-HTML origin collapse) | 83.6% | **100.0%** | **+16.4 pp** |
| **Poison & Tier-4 Slop Rejection Rate** | 0.0% | **100.0%** | **+100.0 pp** |
| **Ground-Truth Fact Accuracy** (HTML + Search Summary) | 98.0% (147/150) | **99.3% (149/150)** | **+1.3 pp** |
| **HTML-Body-Only Fact Coverage** (excl. 88 binary PDFs & 403s) | 97.3% (146/150) | **39.3% (59/150)** | **-58.0 pp** |
| **Mean Upstream Hops (Overhead)** | 0.00 | 0.92 | +0.92 hops |
| **Mean Full-HTML Local Audit Runtime** | — | 256.6 ms | local CPU |

## Breakdown by Commercial Preset (Full-HTML Live Web)

| Category | Queries | Baseline T1/2 Share | Skill T1/2 Share | Baseline ≥1 T1 | Skill ≥1 T1 | Baseline Fact Acc | Skill Fact Acc |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `b2b_due_diligence` | 17 | 18.5% | **100.0%** | 64.7% | **100.0%** | 100.0% | **98.0%** |
| `competitor_channel_intel` | 17 | 8.9% | **47.4%** | 29.4% | **58.8%** | 96.1% | **100.0%** |
| `regulatory_compliance` | 16 | 22.4% | **100.0%** | 68.8% | **100.0%** | 97.9% | **100.0%** |

## Breakdown by Language (Full-HTML Live Web)

| Language | Queries | Baseline T1/2 Share | Skill T1/2 Share | Baseline Fact Acc | Skill Fact Acc |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `EN` | 17 | 15.2% | **79.2%** | 100.0% | **100.0%** |
| `ZH` | 17 | 19.5% | **82.4%** | 96.1% | **100.0%** |
| `JA` | 16 | 14.6% | **84.9%** | 97.9% | **97.9%** |
