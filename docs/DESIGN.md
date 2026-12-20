# Upstream Verify Skill (`upstream-verify-skill`) — Project Specification

> **Purpose**: Build an open-source, standards-compliant **Agent Skill** (compatible with Antigravity, Claude Code, and Codex) backed by executable Python verification tools and a reproducible benchmark suite. It solves two core failure modes of AI web search: **Circular Reporting (二手同源重复引用)** and **GEO / SEO Astroturfing Poisoning (水军软文投毒)**, forcing AI agents to trace claims back to upstream primary sources.

---

## 1. Dual Positioning (Open-Source + Career ROI)

1. **GitHub / Developer Community Positioning (General-Purpose)**:
   - A clean, modular, plug-and-play Agent Skill that upgrades any LLM agent's web research workflow from "blindly summarizing top search hits" to "auditing source authority, collapsing duplicate secondary copies, flagging GEO/SEO poisoning, and chasing upstream primary citations."
2. **Built-in Commercial Presets & Benchmark Positioning (Overseas Sales / BD / GTM)**:
   - While the core engine is domain-agnostic, its built-in `presets/` and `benchmark/` showcase real, high-noise **cross-border business intelligence** workflows:
     - **Overseas B2B Prospect / Distributor Due Diligence** (海外客户与代理商背调：穿透皮包公司与公关软文，直达工商注册/财报/海关/官方名录)
     - **Overseas Competitor & Channel Intelligence** (海外竞品与渠道调研：过滤“十大品牌推荐/SEO带货榜”，聚合真实用户反馈与一手评测)
     - **Cross-Border Regulatory & Trade Compliance** (出海监管与政策合规：直达 PMDA / FDA / 海关与政府公报原文，剔除二手焦虑自媒体)

---

## 2. Repository Architecture

```text
upstream-verify-skill/
├── DESIGN.md                        # This specification (remove or move to docs/ before release)
├── SKILL.md                         # Core Agent Skill protocol (Antigravity / Claude Code / Codex compatible)
├── README.md                        # English README with architecture, quickstart & benchmark charts
├── README_zh.md                     # Chinese README
├── LICENSE                          # MIT License
├── pyproject.toml                   # Lightweight Python package & CLI metadata
├── requirements.txt                 # Minimal dependencies
├── scripts/
│   ├── __init__.py
│   ├── source_tier.py               # Tier 1–4 authority classifier (domains, org types, doc types)
│   ├── origin_collapse.py           # Near-duplicate clustering (shingles/SimHash/TF-IDF) + citation/outbound-link upstream tracing -> Effective Independent Sources
│   ├── poison_detector.py           # GEO / SEO astroturfing & content-farm heuristics scorer
│   ├── fetch_clean.py               # Lightweight URL fetcher + main-text/outbound-link/date/author extractor
│   └── verify_sources.py            # Unified CLI entrypoint (takes search results JSON -> outputs structured audit JSON + Markdown summary)
├── presets/
│   ├── b2b_due_diligence.md         # Preset rules & Tier-1 registries for global/JP/US/EU B2B checks
│   ├── competitor_channel_intel.md  # Preset rules for Amazon/Reddit/vertical community vs SEO listicles
│   └── regulatory_compliance.md     # Preset rules for PMDA, FDA, EU MDR, USTR, customs & official gazettes
├── benchmark/
│   ├── queries.json                 # 24–30 high-pollution EN/ZH/JA queries with verifiable ground truth
│   ├── run_benchmark.py             # Reproducible Baseline vs. Skill evaluation runner
│   ├── score_results.py             # Automated metrics calculator + chart generator
│   └── results/                     # Raw logged JSON outputs & generated PNG comparison charts
└── tests/
    ├── test_source_tier.py
    ├── test_origin_collapse.py
    └── test_poison_detector.py
```

---

## 3. Core Technical Mechanisms (Not Just a Prompt)

### 3.1 Four-Tier Authority Taxonomy (`scripts/source_tier.py`)
Every candidate URL/document is scored and tagged into an explicit hierarchy:
- **Tier 1 (Primary / Authoritative Upstream)**: Official government/regulatory portals (`.gov`, `.go.jp`, `pmda.go.jp`, `fda.gov`, `ustr.gov`, `nta.go.jp`), statutory filings (`sec.gov`, `edinet`, official IR/annual reports), peer-reviewed papers/DOIs (`pubmed`, `nature`, `ieee`, `arxiv` with provenance note), official product documentation/changelogs, official statistical bureaus.
- **Tier 2 (Reputable Secondary / Industry Standards)**: Top-tier news wires & financial press (Reuters, Bloomberg, Nikkei, FT), recognized industry associations, transparent methodology research institutions.
- **Tier 3 (First-Hand Community / Field Evidence)**: Unaffiliated real-user threads, GitHub issues, verified buyer reviews, Reddit / vertical forums where individuals report direct experience (valuable for product pain points, NOT for legal/financial facts).
- **Tier 4 (Low-Trust / Secondary Aggregators / Content Farms)**: Syndicated rewrite blogs, SEO affiliate listicles ("Top 10 Best X in 2026"), anonymous Zhihu/Baijiahao/Sohu/WeChat reposts without primary links, press-release wire spam.

### 3.2 Origin Collapse & Independent Source Counting (`scripts/origin_collapse.py`)
Solves the *"5 reposts = 5 independent confirmations"* illusion:
- Extracts text fingerprints (character/word n-gram shingles + SimHash / cosine TF-IDF similarity) to cluster near-duplicate articles and syndicated rewrites.
- Extracts outbound URLs, named citations (DOIs, report IDs, quoted upstream domains), and publication timestamps to identify the **earliest / upstream parent** within each cluster.
- Outputs:
  - `raw_source_count`: Total retrieved documents
  - `independent_source_count`: Collapsed truly independent clusters
  - `redundancy_ratio`: `1 - (independent_source_count / raw_source_count)`
  - `upstream_leads`: High-value primary URLs referenced inside secondary articles that the Agent **must** fetch next before synthesizing an answer.

### 3.3 Anti-GEO / Astroturfing Poisoning Detector (`scripts/poison_detector.py`)
Flags likely AI-poisoned or paid PR pages using interpretable, rule + lexical signals (supporting EN / ZH / JA):
- Listicle & affiliate bait patterns (`2026最新十大推荐`, `盘点最值得买的`, `Best X for 2026 [Updated]`, `おすすめランキング`, heavy affiliate query params).
- Promotional / PR boilerplate density (excessive superlatives, brand-name repetition spike, zero negative tradeoffs, missing author/date/methodology).
- Unsourced numeric claims (hard stats or rankings stated with zero outbound links or named primary datasets).
- Outputs a `poison_risk_score` (`0.0–1.0`), `risk_level` (`low` / `medium` / `high`), and human-readable `triggered_flags`.

### 3.4 Agent Workflow Protocol (`SKILL.md`)
Defines a strict 5-step execution loop for the host Agent:
1. **Query Classification & Preset Selection**: Identify domain (B2B due diligence / competitor intel / regulatory / general) and load target Tier-1 source expectations.
2. **Initial Search & Extraction**: Gather candidate results and pass them to `scripts/verify_sources.py`.
3. **Audit & Collapse**: Inspect the JSON audit report (T1–T4 distribution, collapsed clusters, poison flags, and extracted `upstream_leads`).
4. **Mandatory Upstream Hop (Max 2 Hops)**: If Tier-1/2 independent sources are below threshold or `upstream_leads` exist, the Agent MUST run targeted follow-up searches/fetches directly on the upstream primary sources (e.g., `site:pmda.go.jp`, official IR PDF, original paper/stat table) and re-audit.
5. **Evidence-Graded Synthesis**: Produce the final answer with an explicit **Source Provenance Table** showing: Claim → Tier → Independent Source Count → Collapsed Duplicates → Poisoning Warnings (and explicitly state *"Unverified / Insufficient Upstream Evidence"* when no T1/T2 source exists).

---

## 4. Reproducible Quantitative Benchmark (`benchmark/`)

> **Iron Rule**: Zero fabricated or hand-waved metrics. Every number published in `README.md` must come from logged, reproducible JSON outputs committed in `benchmark/results/`.

### 4.1 Dataset (`benchmark/queries.json`)
- **24–30 real, high-noise queries** balanced across:
  - **Languages**: Chinese, English, Japanese.
  - **Categories**:
    1. Overseas B2B company / distributor verification & corporate facts (8–10 queries)
    2. Consumer electronics / medical device competitor pricing, market share & user pain points — heavily polluted by SEO/GEO "Top 10" listicles (8–10 queries)
    3. Cross-border regulatory / tariff / tax / medical approval facts (e.g., PMDA, FDA 510(k), Section 301, Japan tax rules) where Chinese/English blogs frequently misquote laws (8–10 queries)
  - Each query includes `ground_truth_facts` (verifiable official facts) and `known_traps` (common SEO/rumor/secondary-misquote pitfalls).

### 4.2 Metrics (Baseline vs. `upstream-verify-skill`)
1. **Tier-1/2 Primary Source Share (%)**: Fraction of cited evidence from Tier 1 & Tier 2 upstream sources.
2. **Effective Source Independence / Redundancy Compression (%)**: Reduction in circular/duplicate secondary citations.
3. **Poisoning / SEO Slop Rejection Rate (%)**: Percentage of flagged Tier-4 / astroturfing sources excluded from final synthesis.
4. **Ground-Truth Fact Accuracy (%)**: Checklist match against verifiable `ground_truth_facts` without falling for `known_traps`.
5. **Overhead Disclosure**: Transparently log extra hops / latency so the evaluation is intellectually honest.

---

## 5. Strict 2-Day Sprint Plan (Anti-Scope-Creep)

- **Phase 1 (Day 1 Afternoon — ~2–3h)**:
  - Initialize repo structure, `pyproject.toml`, `requirements.txt`, `LICENSE`, `.gitignore`.
  - Implement and unit-test `source_tier.py`, `origin_collapse.py`, `poison_detector.py`, `fetch_clean.py`, and unified CLI `verify_sources.py`.
  - Verify all unit tests pass on Windows PowerShell 5.1 with clean UTF-8 handling.
- **Phase 2 (Day 1 Evening — ~1.5h)**:
  - Write `SKILL.md` (clean, concise, directly installable by Antigravity / Claude Code / Codex).
  - Write the 3 commercial `presets/` (`b2b_due_diligence.md`, `competitor_channel_intel.md`, `regulatory_compliance.md`).
  - Run an end-to-end smoke test on 3 noisy real-world queries.
- **Phase 3 (Day 2 Morning — ~2–3h)**:
  - Author `benchmark/queries.json` (24–30 multilingual high-pollution queries with gold-standard ground truth).
  - Run reproducible Baseline vs. Skill evaluation (`run_benchmark.py` + `score_results.py`), save raw logs to `benchmark/results/`, and generate clean comparison charts (PNG).
- **Phase 4 (Day 2 Afternoon — ~1.5h)**:
  - Write sharp, recruiter- and developer-friendly `README.md` (EN) and `README_zh.md` (ZH) featuring real benchmark tables, charts, and copy-paste usage examples.
  - Initialize git repo, verify zero secrets/temp clutter, and push to GitHub.
  - Summarize final verified metrics so they can be plugged straight into the resume.

---

## 6. Engineering & Compatibility Guardrails
- **Environment**: Windows OS + PowerShell 5.1; use a local `.venv` inside the repo (no global `pip install`).
- **Lightweight Stack**: Standard library + minimal pure-Python / common packages (`requests` or `httpx`, `beautifulsoup4`, `scikit-learn` or pure-Python TF-IDF/SimHash, `pytest`, `matplotlib`). Avoid heavy GPU/torch dependencies so any user can run it in seconds.
- **Offline-Safe Testing**: All unit tests in `tests/` must run deterministically offline using realistic fixtures.
