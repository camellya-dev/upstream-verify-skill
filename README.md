# `upstream-verify-skill`

**An open-source Agent Skill & lightweight Python verification toolkit that eliminates Circular Reporting, GEO/SEO Poisoning, and Paywall/PDF Survivorship Bias in AI web research.**

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB.svg)](pyproject.toml)
[![Tests: 71 Passed](https://img.shields.io/badge/Tests-71%20passed-22C55E.svg)](tests/)
[![Languages: EN / ZH / JA](https://img.shields.io/badge/Multilingual-EN%20%7C%20ZH%20%7C%20JA-6366F1.svg)](SKILL.md)

[English](README.md) | [简体中文](README_zh.md)

---

## Why This Exists

Standard web-searching AI agents systematically fail on high-stakes commercial research (B2B due diligence, competitor/channel intelligence, and cross-border regulatory compliance) for three structural reasons:

1. **Circular Reporting ("Echo Chamber Inflation")**: Five different domains rewrite or translate the same press release or agency blog. Standard agents count them as 5 independent confirmations when the true independent source count is **1**.
2. **GEO / SEO Astroturfing & Stealth Sponsorships**: Top search results for product comparisons, vendor checks, and compliance guides are dominated by affiliate listicles (`?tag=`, `amzn.to`, `valuecommerce`), paid PR wires, and coordinated launch-week creator campaigns.
3. **Crawler Survivorship Bias (Empirically Observed)**: SEO spam blogs are 100% open HTML begging to be scraped, whereas real Tier-1 statutory filings and official regulations are heavily published as **binary PDFs** or behind **anti-bot `403` walls**. Naive scraper agents that silently drop unreadable URLs systematically abandon official sources and fall back to SEO slop.

`upstream-verify-skill` combines a **standards-compliant Agent Skill protocol (`SKILL.md` + 3 commercial workflow presets)** with a **zero-bloat executable Python audit pipeline (`scripts/`)** (only 2 runtime dependencies: `requests` and `beautifulsoup4`). It works out of the box with **Antigravity**, **Claude Code**, **OpenAI Codex**, and any Agent Skills-compatible runtime.

---

## How It Works

```mermaid
flowchart LR
    Q["User Query\n(EN / ZH / JA)"] --> S1["1. Initial Web Search\n(Standard Retrieval)"]
    S1 --> A["2. Local Python Audit\nscripts/verify_sources.py"]
    subgraph Audit ["Executable Verification Pipeline"]
        F["fetch_clean.py\nLive HTML / Dates / Outbound Links / PDF & 403 Detection"]
        T["source_tier.py\nTier 1-4 Authority Taxonomy & Redirect Unwrapping"]
        O["origin_collapse.py\nSimHash + Shingle + TF-IDF + Citation & Cross-Lingual Collapse"]
        P["poison_detector.py\nGEO / Affiliate / Commercial-Incentive Risk Scoring"]
    end
    A --> Audit
    Audit --> G{"Verify Gate\nEnough clean independent\nTier 1/2 sources?"}
    G -- "No (Hop Triggered)" --> H["3. Targeted Upstream Hop\nsite:sec.gov / nta.go.jp / europa.eu / reddit.com"]
    H --> A
    G -- "Yes (Pass)" --> R["4. Conflict Resolution & Synthesis\nStatutory > Lab > Official Docs > Marketing > Community\n+ Full Source Provenance Table + PDF/403 Disclosure"]
```

### Key Design Principles
- **First-Party Split Standard**: Official investor relations filings, statutory notices, and technical datasheets (`ir.*`, `docs.*`, `.pdf`) are **Tier 1**, while corporate marketing comparison blogs (`/blog/`, `/compare/`, `/why-us/`) are automatically downgraded to **Tier 2 (`official_entity_marketing`)**.
- **Structural Commercial-Incentive Evaluation (Not Identity Labeling)**: Never blindly trust a creator's verbal *"not sponsored / 非商单"* claim—and never blanket-ban all creators either. `SKILL.md` + `poison_detector.py` assess structural incentives: product lifecycle (discontinued vs. newly launched SKU), pre-launch seeding (`送测`/`review unit`/`先行レビュー`), launch-week matrix clustering, and sponsor-subject alignment (distinguishing brand-aligned ads from unrelated mid-roll sponsors or creator-owned non-competing merch), with explicit negation guards (`非商单`, `not sponsored`, `案件ではありません`).
- **Temporal Staleness & Survivorship-Bias Guards**: Extracts real publication dates to warn on outdated regulatory/product sources by workflow freshness thresholds, and explicitly alerts the agent when Tier-1 PDFs or `403`/paywalled sources fail HTML extraction instead of silently discarding them.

---

## Verified Benchmark Results

To avoid both "toy offline-only benchmarks" and "unreproducible anecdotes," we evaluate `upstream-verify-skill` on **two separate, transparently labeled suites**:

### 1. Headline Evaluation: N=50 Full-HTML Real Live Web Benchmark (713 Live URLs)

50 real-world public queries (**17 B2B Due Diligence, 17 Competitor & Channel Intel, 16 Regulatory Compliance** across **17 EN, 17 ZH, 16 JA**) executed live against Google Search (96 total searches: 50 Baseline + 46 triggered Upstream Hops; 4 queries satisfied in 0 extra hops). All **713 unique live citation URLs** were fetched over real HTTP via `scripts/fetch_clean.py` (**424 full HTML pages / 2,421,467 extracted chars / 3,440 outbound links / 304 publication dates + 88 official PDFs + 49 HTTP 4xx/5xx blocks + 140 timeouts + 15 JS-empty SPAs**) and audited end-to-end through `scripts/verify_sources.py`.

![Full-HTML Live Web Evaluation Overall Comparison](benchmark/results/live_web_comparison.png)

| Metric (N=50 Real Live Queries, 713 Live URLs) | Live Baseline (Standard Search) | `upstream-verify-skill` | Delta |
| :--- | :---: | :---: | :---: |
| **Tier-1 Official Source Share** | 15.2% | **77.4%** | **+62.2 pp** |
| **Tier-1/2 Primary Source Share** | 16.5% | **82.1%** | **+65.6 pp** |
| **Queries Backed by ≥1 Tier-1 Official Source** | 54.0% (27/50) | **86.0% (43/50)** | **+32.0 pp** |
| **Effective Source Independence** *(post full-HTML origin collapse)* | 83.6% | **100.0%** | **+16.4 pp** |
| **Poison & Tier-4 Slop Rejection Rate** | 0.0% | **100.0%** | **+100.0 pp** |
| **Ground-Truth Fact Accuracy** *(HTML + Search Summary)* | 98.0% (147/150) | **99.3% (149/150)** | **+1.3 pp** |
| **Mean Upstream Hops (Overhead)** | 0.00 | 0.92 | +0.92 hops |
| **Mean Local Full-HTML Audit Runtime** | — | 256.6 ms | local CPU |

![Full-HTML Live Web Evaluation by Commercial Workflow](benchmark/results/live_web_category_breakdown.png)

**Real-World Deep Audit Telemetry across the 713 Live URLs:**
- **Origin Collapse**: Found **60** real duplicate/derived clusters, collapsing **135** redundant live pages (including **40 cross-domain collapses**, e.g., secondary analyst blogs directly citing official corporate IR PDFs).
- **GEO / Affiliate / Poisoning Detection**: Flagged **41** live pages as medium/high risk (**13** high, **28** medium) by inspecting live HTML for `?tag=`, `amzn.to`, `valuecommerce.com`, listicle titles, and superlative spam; identified **50** high commercial-conflict pages and **45** `uncertain_creator` pages.
- **Temporal Staleness & Survivorship-Bias Alerts**: Flagged **87** stale live pages across **35/50** queries and triggered paywall/PDF survivorship-bias warnings on **32/50** queries.
- **Empirical Proof of Crawler Survivorship Bias**: When restricting fact matching strictly to *plain-HTML extracted bodies* (excluding the 88 binary official PDFs and 49 HTTP 4xx/5xx blocks), Baseline's open-HTML SEO blogs reached **97.3%** text coverage while Skill's Tier-1 primary pool dropped to **39.3%**—proving quantitatively why naive scraping agents that skip PDFs/403s silently degrade into SEO-slop synthesizers.
- **Live Breakdown by Preset**:
  - `b2b_due_diligence` (17): Tier-1/2 Share `18.5% → 100.0%` | ≥1 Tier-1 `64.7% → 100.0%` | Fact Acc `100.0% → 98.0%`
  - `competitor_channel_intel` (17): Tier-1/2 Share `8.9% → 47.4%` *(intentionally retains clean Tier-3 user communities like Reddit/Kakaku)* | ≥1 Tier-1 `29.4% → 58.8%` | Fact Acc `96.1% → 100.0%`
  - `regulatory_compliance` (16): Tier-1/2 Share `22.4% → 100.0%` | ≥1 Tier-1 `68.8% → 100.0%` | Fact Acc `97.9% → 100.0%`

Full live logs: [`benchmark/results/live_web_summary.md`](benchmark/results/live_web_summary.md) | [`benchmark/results/live_web_eval.json`](benchmark/results/live_web_eval.json)

---

### 2. Offline CI Regression Suite: N=100 Unique Synthetic Adversarial Cases

To enable **1-second offline reproduction** without search API keys and stress-test edge cases (PR wire clones, cross-lingual rumor loops, coordinated KOL launch waves, expired statutes, and unmarked stealth creator posts), we provide **100 completely distinct, zero-repetition synthetic adversarial cases** (`34 B2B`, `33 Competitor`, `33 Regulatory`; `34 EN`, `33 ZH`, `33 JA`) in [`benchmark/queries.json`](benchmark/queries.json).

![Offline Adversarial Regression Overall Comparison](benchmark/results/baseline_vs_skill_metrics.png)

| Metric (N=100 Unique Offline Adversarial Cases) | Baseline | `upstream-verify-skill` | Delta |
| :--- | :---: | :---: | :---: |
| **Tier-1/2 Primary Source Share** | 2.7% | **86.4%** | **+83.7 pp** |
| **Effective Source Independence** | 57.6% | **98.5%** | **+40.9 pp** |
| **Poisoning / SEO Slop Rejection Rate** | 0.0% | **100.0%** | **+100.0 pp** |
| **Ground-Truth Fact Accuracy** | 18.0% | **98.0%** | **+80.0 pp** |
| **Known-Trap Avoidance Rate** | 1.0% | **96.0%** | **+95.0 pp** |
| **Mean Upstream Hops (Overhead)** | 0.00 | 0.97 | +0.97 hops |
| **Mean Local Audit Runtime** | — | 7.04 ms | local CPU |

![Offline Regression Breakdown by Commercial Preset](benchmark/results/category_breakdown.png)

> **Honest Boundary Note**: Known-Trap Avoidance is **96.0%** (not 100%) by design—3 deliberate unmarked stealth creator posts written in balanced prose on Tier-3 community platforms slipped past pure lexical heuristics, honestly reflecting the realistic ceiling of rule-based detection without human/LLM-level commercial forensics.

---

## Quick Start & Installation

### 1. Clone & Install Minimal Dependencies

```bash
git clone https://github.com/camellya-dev/upstream-verify-skill.git
cd upstream-verify-skill

python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate

pip install -r requirements.txt
```

*(Optional dev/benchmark dependencies for tests & charts: `pip install pytest matplotlib`)*

### 2. Install as an Agent Skill

- **Antigravity**: Copy this repository folder into `.agent/skills/upstream-verify-skill/` (workspace) or `~/.gemini/antigravity/skills/upstream-verify-skill/` (global).
- **Claude Code**: Copy into `.claude/skills/upstream-verify-skill/` or `~/.claude/skills/upstream-verify-skill/`.
- **OpenAI Codex**: Copy into `.codex/skills/upstream-verify-skill/` or reference `SKILL.md` directly.

### 3. Run the Verification CLI Standalone

```bash
# Audit live URLs directly (fetches clean HTML, scores tiers/poisoning, collapses duplicates, surfaces upstream leads)
python scripts/verify_sources.py \
  --preset regulatory_compliance \
  --query "Japan PMDA medical device QMS ordinance 169" \
  --urls "https://www.pmda.go.jp/english/review-services/outline/0002.html" \
  --format markdown

# Audit a JSON batch of candidate search results
python scripts/verify_sources.py \
  --input candidates.json \
  --preset b2b_due_diligence \
  --target-domains "keyence.co.jp,keyence.com" \
  --format json
```

### 4. Reproduce Unit Tests & Benchmarks

```bash
# Run all 71 unit tests (~0.5s)
pytest -q

# Reproduce the 100-query offline adversarial benchmark & regenerate PNG charts (~1.2s)
python benchmark/run_benchmark.py
python benchmark/score_results.py

# Re-score the 50-query full-HTML live web benchmark from logged audit data
python benchmark/score_live_eval.py

# (Optional) Re-fetch all 713 live URLs over HTTP and re-run the full live HTML audit (~2 min)
python benchmark/run_live_html_audit.py
```

---

## Repository Structure

```text
upstream-verify-skill/
├── SKILL.md                          # Core Agent Skill protocol (Antigravity / Claude Code / Codex)
├── presets/                          # Domain-specific verification rubrics
│   ├── b2b_due_diligence.md          # Corporate filings, registries, sanctions screening
│   ├── competitor_channel_intel.md   # Specs, independent labs, unincentivized user pain points
│   └── regulatory_compliance.md      # Statutory rules, effective dates, amendment tracking
├── scripts/                          # Minimal-dependency Python verification engine
│   ├── fetch_clean.py                # Live HTTP fetcher, HTML boilerplate removal, date/link/PDF extraction
│   ├── source_tier.py                # Tier 1-4 authority taxonomy, redirect unwrapping, /blog/ downgrade
│   ├── origin_collapse.py            # SimHash, shingles, TF-IDF, citation chains, cross-lingual & PR-wave collapse
│   ├── poison_detector.py            # EN/ZH/JA GEO/SEO/affiliate & structural commercial-incentive scorer
│   └── verify_sources.py             # Unified CLI, verify gate, staleness & survivorship-bias guards
├── benchmark/                        # Reproducible Live + Offline evaluation suites
│   ├── live_queries.json             # 50 real-world EN/ZH/JA public queries
│   ├── run_live_html_audit.py        # Concurrent live HTTP fetcher + full audit_sources() runner (713 URLs)
│   ├── score_live_eval.py            # Full-HTML live web scorer & chart generator
│   ├── queries.json                  # 100 unique offline synthetic adversarial regression cases
│   ├── run_benchmark.py              # Offline benchmark runner
│   ├── score_results.py              # Offline scorer & chart generator
│   └── results/                      # Logged JSON summaries, Markdown reports, and 4 verified PNG charts
├── tests/                            # 71 deterministic pytest unit tests
├── docs/DESIGN.md                    # Full architecture & design rationale
├── requirements.txt                  # Minimal runtime deps: requests, beautifulsoup4
└── LICENSE                           # MIT
```

---

## License

MIT License — see [LICENSE](LICENSE).
