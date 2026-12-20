"""Automated benchmark metrics calculator and comparison chart generator.

Reads ``benchmark/results/benchmark_run.json`` produced by ``run_benchmark.py`` and:
  1. Computes exact aggregate, per-category, and per-language metrics.
  2. Writes ``benchmark/results/summary_metrics.json`` and ``summary_table.md``.
  3. Generates high-DPI publication-ready comparison charts (PNG) in
     ``benchmark/results/``.
"""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def _aggregate(entries: List[Dict[str, Any]], key: str) -> Dict[str, Any]:
    n = len(entries)
    if n == 0:
        return {}
    runs = [e[key] for e in entries]

    total_cited = sum(r["cited_source_count"] for r in runs)
    total_t12 = sum(r["tier12_source_count"] for r in runs)
    total_indep = sum(r["independent_source_count"] for r in runs)
    total_slop_seen = sum(r["slop_encountered"] for r in runs)
    total_slop_excluded = sum(r["slop_excluded"] for r in runs)
    total_facts = sum(r["facts_total"] for r in runs)
    total_facts_matched = sum(r["facts_matched"] for r in runs)
    total_traps = sum(r["traps_total"] for r in runs)
    total_traps_triggered = sum(r["traps_triggered"] for r in runs)

    avg_t12_share = sum(r["tier12_share"] for r in runs) / n
    avg_redundancy = sum(r["redundancy_ratio"] for r in runs) / n
    effective_independence = (total_indep / total_cited) if total_cited else 0.0
    slop_rejection = (total_slop_excluded / total_slop_seen) if total_slop_seen else 1.0
    fact_accuracy = (total_facts_matched / total_facts) if total_facts else 0.0
    trap_avoidance = (1.0 - total_traps_triggered / total_traps) if total_traps else 1.0
    avg_hops = sum(r["hops_executed"] for r in runs) / n
    avg_ms = sum(r["runtime_ms"] for r in runs) / n

    return {
        "query_count": n,
        "tier12_primary_share_pct": round(avg_t12_share * 100.0, 1),
        "tier12_micro_share_pct": round((total_t12 / total_cited) * 100.0, 1) if total_cited else 0.0,
        "effective_independence_pct": round(effective_independence * 100.0, 1),
        "residual_redundancy_pct": round(avg_redundancy * 100.0, 1),
        "poison_slop_rejection_pct": round(slop_rejection * 100.0, 1),
        "ground_truth_fact_accuracy_pct": round(fact_accuracy * 100.0, 1),
        "trap_avoidance_rate_pct": round(trap_avoidance * 100.0, 1),
        "mean_upstream_hops": round(avg_hops, 2),
        "mean_local_audit_ms": round(avg_ms, 2),
        "totals": {
            "cited_sources": total_cited,
            "independent_sources": total_indep,
            "tier12_sources": total_t12,
            "slop_encountered": total_slop_seen,
            "slop_excluded": total_slop_excluded,
            "facts_matched": total_facts_matched,
            "facts_total": total_facts,
            "traps_triggered": total_traps_triggered,
            "traps_total": total_traps,
        },
    }


def _plot_overall_comparison(summary: Dict[str, Any], out_path: Path) -> None:
    b = summary["overall"]["baseline"]
    s = summary["overall"]["upstream_verify_skill"]

    labels = [
        "Tier-1/2 Primary\nSource Share",
        "Effective Source\nIndependence",
        "Poison / SEO Slop\nRejection Rate",
        "Ground-Truth\nFact Accuracy",
        "Known-Trap\nAvoidance Rate",
    ]
    baseline_vals = [
        b["tier12_primary_share_pct"],
        b["effective_independence_pct"],
        b["poison_slop_rejection_pct"],
        b["ground_truth_fact_accuracy_pct"],
        b["trap_avoidance_rate_pct"],
    ]
    skill_vals = [
        s["tier12_primary_share_pct"],
        s["effective_independence_pct"],
        s["poison_slop_rejection_pct"],
        s["ground_truth_fact_accuracy_pct"],
        s["trap_avoidance_rate_pct"],
    ]

    x = np.arange(len(labels))
    width = 0.36

    plt.rcParams.update({"font.sans-serif": ["DejaVu Sans"], "axes.edgecolor": "#CBD5E1"})
    fig, ax = plt.subplots(figsize=(10.5, 5.4), dpi=180)
    fig.patch.set_facecolor("#FFFFFF")
    ax.set_facecolor("#F8FAFC")

    bars_b = ax.bar(x - width / 2, baseline_vals, width, label="Baseline (Standard Search)", color="#94A3B8", edgecolor="#64748B", linewidth=0.8)
    bars_s = ax.bar(x + width / 2, skill_vals, width, label="upstream-verify-skill", color="#2563EB", edgecolor="#1D4ED8", linewidth=0.8)

    ax.set_ylabel("Score (%)", fontsize=11, fontweight="bold", color="#1E293B")
    ax.set_title(
        f"Baseline vs. upstream-verify-skill ({summary['query_count']} Multilingual EN/ZH/JA Queries)",
        fontsize=13,
        fontweight="bold",
        color="#0F172A",
        pad=14,
    )
    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=9.5, color="#1E293B")
    ax.set_ylim(0, 120)
    ax.yaxis.grid(True, linestyle="--", alpha=0.55, color="#CBD5E1")
    ax.set_axisbelow(True)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    for bar in bars_b:
        h = bar.get_height()
        ax.annotate(
            f"{h:.1f}%",
            xy=(bar.get_x() + bar.get_width() / 2, h),
            xytext=(0, 4),
            textcoords="offset points",
            ha="center",
            va="bottom",
            fontsize=8.5,
            color="#475569",
            fontweight="bold",
        )
    for bar in bars_s:
        h = bar.get_height()
        ax.annotate(
            f"{h:.1f}%",
            xy=(bar.get_x() + bar.get_width() / 2, h),
            xytext=(0, 4),
            textcoords="offset points",
            ha="center",
            va="bottom",
            fontsize=8.8,
            color="#1E3A8A",
            fontweight="bold",
        )

    overhead_note = (
        f"Overhead Disclosure: Avg +{s['mean_upstream_hops']:.2f} upstream hop/query | "
        f"Local Python audit latency: {s['mean_local_audit_ms']:.2f} ms/query"
    )
    ax.text(
        0.5,
        -0.17,
        overhead_note,
        transform=ax.transAxes,
        ha="center",
        va="top",
        fontsize=8.8,
        color="#475569",
        style="italic",
    )
    ax.legend(
        loc="upper center",
        bbox_to_anchor=(0.5, 1.01),
        ncol=2,
        frameon=True,
        facecolor="#FFFFFF",
        edgecolor="#E2E8F0",
        fontsize=9.5,
    )

    plt.tight_layout()
    fig.savefig(out_path, dpi=180, bbox_inches="tight")
    plt.close(fig)


def _plot_category_breakdown(summary: Dict[str, Any], out_path: Path) -> None:
    cat_order = ["b2b_due_diligence", "competitor_channel_intel", "regulatory_compliance"]
    cat_labels = [
        f"B2B Due Diligence\n({summary['by_category']['b2b_due_diligence']['baseline']['query_count']} queries)",
        f"Competitor & Channel Intel\n({summary['by_category']['competitor_channel_intel']['baseline']['query_count']} queries)",
        f"Regulatory Compliance\n({summary['by_category']['regulatory_compliance']['baseline']['query_count']} queries)",
    ]

    b_acc = [summary["by_category"][c]["baseline"]["ground_truth_fact_accuracy_pct"] for c in cat_order]
    s_acc = [summary["by_category"][c]["upstream_verify_skill"]["ground_truth_fact_accuracy_pct"] for c in cat_order]
    b_t12 = [summary["by_category"][c]["baseline"]["tier12_primary_share_pct"] for c in cat_order]
    s_t12 = [summary["by_category"][c]["upstream_verify_skill"]["tier12_primary_share_pct"] for c in cat_order]

    x = np.arange(len(cat_order))
    width = 0.34

    fig, axes = plt.subplots(1, 2, figsize=(11.2, 4.6), dpi=180, sharey=True)
    fig.patch.set_facecolor("#FFFFFF")

    panels = [
        (axes[0], "Ground-Truth Fact Accuracy (%)", b_acc, s_acc, "#0EA5E9", "#0284C7"),
        (axes[1], "Tier-1/2 Primary Source Share (%)", b_t12, s_t12, "#10B981", "#059669"),
    ]

    for ax, title, bv, sv, color_s, edge_s in panels:
        ax.set_facecolor("#F8FAFC")
        bars_b = ax.bar(x - width / 2, bv, width, label="Baseline", color="#94A3B8", edgecolor="#64748B", linewidth=0.8)
        bars_s = ax.bar(x + width / 2, sv, width, label="upstream-verify-skill", color=color_s, edgecolor=edge_s, linewidth=0.8)
        ax.set_title(title, fontsize=11.5, fontweight="bold", color="#0F172A", pad=10)
        ax.set_xticks(x)
        ax.set_xticklabels(cat_labels, fontsize=9, color="#1E293B")
        ax.set_ylim(0, 122)
        ax.yaxis.grid(True, linestyle="--", alpha=0.55, color="#CBD5E1")
        ax.set_axisbelow(True)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.legend(
            loc="upper center",
            bbox_to_anchor=(0.5, 1.01),
            ncol=2,
            frameon=True,
            facecolor="#FFFFFF",
            edgecolor="#E2E8F0",
            fontsize=8.8,
        )

        for bar in bars_b:
            h = bar.get_height()
            ax.annotate(f"{h:.1f}%", xy=(bar.get_x() + bar.get_width() / 2, h), xytext=(0, 3), textcoords="offset points", ha="center", va="bottom", fontsize=8.3, color="#475569", fontweight="bold")
        for bar in bars_s:
            h = bar.get_height()
            ax.annotate(f"{h:.1f}%", xy=(bar.get_x() + bar.get_width() / 2, h), xytext=(0, 3), textcoords="offset points", ha="center", va="bottom", fontsize=8.5, color="#0F172A", fontweight="bold")

    axes[0].set_ylabel("Score (%)", fontsize=10.5, fontweight="bold", color="#1E293B")
    fig.suptitle(
        f"Offline Regression Breakdown Across Commercial Presets (N={summary['query_count']} EN / ZH / JA Queries)",
        fontsize=13,
        fontweight="bold",
        color="#0F172A",
        y=1.02,
    )
    plt.tight_layout()
    fig.savefig(out_path, dpi=180, bbox_inches="tight")
    plt.close(fig)


def _render_summary_markdown(summary: Dict[str, Any]) -> str:
    b = summary["overall"]["baseline"]
    s = summary["overall"]["upstream_verify_skill"]

    def _delta(sv: float, bv: float) -> str:
        diff = sv - bv
        sign = "+" if diff >= 0 else ""
        return f"{sign}{diff:.1f} pp"

    lines = [
        f"# Benchmark Results Summary ({summary['query_count']} Multilingual Queries: EN / ZH / JA)",
        "",
        "## Overall: Baseline vs. `upstream-verify-skill`",
        "",
        "| Metric | Baseline (Standard Search) | `upstream-verify-skill` | Delta |",
        "| :--- | :---: | :---: | :---: |",
        f"| **Tier-1/2 Primary Source Share** | {b['tier12_primary_share_pct']:.1f}% | **{s['tier12_primary_share_pct']:.1f}%** | **{_delta(s['tier12_primary_share_pct'], b['tier12_primary_share_pct'])}** |",
        f"| **Effective Source Independence** | {b['effective_independence_pct']:.1f}% | **{s['effective_independence_pct']:.1f}%** | **{_delta(s['effective_independence_pct'], b['effective_independence_pct'])}** |",
        f"| **Poisoning / SEO Slop Rejection Rate** | {b['poison_slop_rejection_pct']:.1f}% | **{s['poison_slop_rejection_pct']:.1f}%** | **{_delta(s['poison_slop_rejection_pct'], b['poison_slop_rejection_pct'])}** |",
        f"| **Ground-Truth Fact Accuracy** | {b['ground_truth_fact_accuracy_pct']:.1f}% | **{s['ground_truth_fact_accuracy_pct']:.1f}%** | **{_delta(s['ground_truth_fact_accuracy_pct'], b['ground_truth_fact_accuracy_pct'])}** |",
        f"| **Known-Trap Avoidance Rate** | {b['trap_avoidance_rate_pct']:.1f}% | **{s['trap_avoidance_rate_pct']:.1f}%** | **{_delta(s['trap_avoidance_rate_pct'], b['trap_avoidance_rate_pct'])}** |",
        f"| **Mean Upstream Hops (Overhead)** | {b['mean_upstream_hops']:.2f} | {s['mean_upstream_hops']:.2f} | +{s['mean_upstream_hops']:.2f} hops |",
        f"| **Mean Local Verification Audit Runtime** | — | {s['mean_local_audit_ms']:.2f} ms | local CPU |",
        "",
        "## Breakdown by Commercial Preset",
        "",
        "| Category | Queries | Baseline Fact Acc | Skill Fact Acc | Baseline T1/2 Share | Skill T1/2 Share | Skill Trap Avoidance |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for cat in ("b2b_due_diligence", "competitor_channel_intel", "regulatory_compliance"):
        cb = summary["by_category"][cat]["baseline"]
        cs = summary["by_category"][cat]["upstream_verify_skill"]
        lines.append(
            f"| `{cat}` | {cb['query_count']} | {cb['ground_truth_fact_accuracy_pct']:.1f}% | "
            f"**{cs['ground_truth_fact_accuracy_pct']:.1f}%** | {cb['tier12_primary_share_pct']:.1f}% | "
            f"**{cs['tier12_primary_share_pct']:.1f}%** | **{cs['trap_avoidance_rate_pct']:.1f}%** |"
        )
    lines.extend([
        "",
        "## Breakdown by Language",
        "",
        "| Language | Queries | Baseline Fact Acc | Skill Fact Acc | Baseline Slop Rejection | Skill Slop Rejection |",
        "| :--- | :---: | :---: | :---: | :---: | :---: |",
    ])
    for lang in ("en", "zh", "ja"):
        lb = summary["by_language"][lang]["baseline"]
        ls = summary["by_language"][lang]["upstream_verify_skill"]
        lines.append(
            f"| `{lang.upper()}` | {lb['query_count']} | {lb['ground_truth_fact_accuracy_pct']:.1f}% | "
            f"**{ls['ground_truth_fact_accuracy_pct']:.1f}%** | {lb['poison_slop_rejection_pct']:.1f}% | "
            f"**{ls['poison_slop_rejection_pct']:.1f}%** |"
        )
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    results_dir = ROOT / "benchmark" / "results"
    run_file = results_dir / "benchmark_run.json"
    run_data = json.loads(run_file.read_text(encoding="utf-8-sig"))
    entries = run_data["results"]

    by_cat: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    by_lang: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for e in entries:
        by_cat[e["category"]].append(e)
        by_lang[e["language"]].append(e)

    summary = {
        "generated_at_utc": run_data["generated_at_utc"],
        "query_count": len(entries),
        "overall": {
            "baseline": _aggregate(entries, "baseline"),
            "upstream_verify_skill": _aggregate(entries, "upstream_verify_skill"),
        },
        "by_category": {
            cat: {
                "baseline": _aggregate(group, "baseline"),
                "upstream_verify_skill": _aggregate(group, "upstream_verify_skill"),
            }
            for cat, group in sorted(by_cat.items())
        },
        "by_language": {
            lang: {
                "baseline": _aggregate(group, "baseline"),
                "upstream_verify_skill": _aggregate(group, "upstream_verify_skill"),
            }
            for lang, group in sorted(by_lang.items())
        },
    }

    (results_dir / "summary_metrics.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    md_text = _render_summary_markdown(summary)
    (results_dir / "summary_table.md").write_text(md_text, encoding="utf-8")

    _plot_overall_comparison(summary, results_dir / "baseline_vs_skill_metrics.png")
    _plot_category_breakdown(summary, results_dir / "category_breakdown.png")

    print(md_text)
    print(f"Saved charts to {results_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
