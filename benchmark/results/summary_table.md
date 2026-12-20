# Benchmark Results Summary (100 Multilingual Queries: EN / ZH / JA)

## Overall: Baseline vs. `upstream-verify-skill`

| Metric | Baseline (Standard Search) | `upstream-verify-skill` | Delta |
| :--- | :---: | :---: | :---: |
| **Tier-1/2 Primary Source Share** | 2.7% | **86.4%** | **+83.7 pp** |
| **Effective Source Independence** | 57.6% | **98.5%** | **+40.9 pp** |
| **Poisoning / SEO Slop Rejection Rate** | 0.0% | **100.0%** | **+100.0 pp** |
| **Ground-Truth Fact Accuracy** | 18.0% | **98.0%** | **+80.0 pp** |
| **Known-Trap Avoidance Rate** | 1.0% | **96.0%** | **+95.0 pp** |
| **Mean Upstream Hops (Overhead)** | 0.00 | 0.97 | +0.97 hops |
| **Mean Local Verification Audit Runtime** | — | 7.04 ms | local CPU |

## Breakdown by Commercial Preset

| Category | Queries | Baseline Fact Acc | Skill Fact Acc | Baseline T1/2 Share | Skill T1/2 Share | Skill Trap Avoidance |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `b2b_due_diligence` | 34 | 14.7% | **100.0%** | 3.5% | **100.0%** | **100.0%** |
| `competitor_channel_intel` | 33 | 10.1% | **99.0%** | 1.5% | **58.8%** | **87.9%** |
| `regulatory_compliance` | 33 | 29.3% | **94.9%** | 3.0% | **100.0%** | **100.0%** |

## Breakdown by Language

| Language | Queries | Baseline Fact Acc | Skill Fact Acc | Baseline Slop Rejection | Skill Slop Rejection |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `EN` | 34 | 15.7% | **98.0%** | 0.0% | **100.0%** |
| `ZH` | 33 | 15.2% | **96.0%** | 0.0% | **100.0%** |
| `JA` | 33 | 23.2% | **100.0%** | 0.0% | **100.0%** |
