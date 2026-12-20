"""Reproducible Baseline vs. upstream-verify-skill benchmark runner.

Executes every query in ``benchmark/queries.json`` under two deterministic conditions:
  1. ``baseline``: Standard unverified web-search synthesis over ``initial_serp_snapshot``
     (no tier filtering, no origin collapse, no poison exclusion, 0 upstream hops).
  2. ``upstream_verify_skill``: Full 5-step protocol invoking ``scripts.verify_sources.audit_sources``,
     executing up to 2 upstream hops when triggered by ``requires_upstream_hop``,
     ``upstream_leads``, ``stale_source_count``, or ``coordinated_campaigns``, and
     synthesizing strictly from verified independent cluster parents.

Logs full per-query raw traces to ``benchmark/results/benchmark_run.json``.
"""

from __future__ import annotations

import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Sequence, Tuple

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.verify_sources import audit_sources


def _match_checklist(selected_docs: Sequence[Dict[str, Any]], items: Sequence[Dict[str, Any]]) -> Tuple[int, List[str]]:
    """Count how many ground-truth facts or known traps appear in the selected documents' text."""
    corpus = "\n".join(
        f"{d.get('title', '')}\n{d.get('text', '')}\n{d.get('url', '')}"
        for d in selected_docs
    ).lower()
    matched_ids: List[str] = []
    for item in items:
        keywords = item.get("any_of") or []
        if any(str(kw).lower() in corpus for kw in keywords):
            matched_ids.append(str(item["id"]))
    return len(matched_ids), matched_ids


def _is_slop_source(audited_entry: Dict[str, Any]) -> bool:
    """Identify sources considered SEO/GEO slop, PR wire spam, or high-conflict seeding."""
    return (
        audited_entry["risk_level"] == "high"
        or audited_entry.get("conflict_of_interest") == "high"
        or audited_entry["tier"] == 4
    )


def _select_skill_evidence(
    all_docs_by_id: Dict[str, Dict[str, Any]],
    audit_report: Dict[str, Any],
    preset: str,
) -> List[Dict[str, Any]]:
    """Apply SKILL.md Step 5 synthesis selection rules strictly on audited sources."""
    audited = audit_report["sources"]
    has_fresh_primary = any(
        s["tier"] <= 2
        and s.get("category") != "official_entity_marketing"
        and not s.get("is_stale")
        and not s.get("fetch_error")
        for s in audited
    )
    has_statutory_tier1 = any(
        s["tier"] == 1
        and s.get("category") in ("government_regulatory", "peer_reviewed", "official_entity_primary")
        and not s.get("is_stale")
        for s in audited
    )

    selected_ids: List[str] = []
    for s in audited:
        # Rule 1: Only independent cluster parents enter synthesis (collapses duplicates & PR waves)
        if not s.get("is_cluster_parent"):
            continue
        # Rule 2: Exclude high poison risk & high commercial conflict (affiliate / PR wire / launch seeding)
        if s["risk_level"] == "high" or s.get("conflict_of_interest") == "high":
            continue
        # Rule 3: Exclude Tier 4 aggregators/farms/unknowns
        if s["tier"] == 4:
            continue
        # Rule 4: Exclude vendor marketing/comparison blogs when statutory/primary evidence exists
        if s.get("category") == "official_entity_marketing" and has_statutory_tier1:
            continue
        # Rule 5: Drop stale secondary/outdated docs once fresher primary evidence is retrieved
        if s.get("is_stale") and has_fresh_primary:
            continue
        # Rule 6: Keep Tier 1/2 everywhere; keep low-conflict / non-seeding Tier 3 field evidence for competitor intel
        if s["tier"] <= 2:
            selected_ids.append(s["id"])
        elif s["tier"] == 3:
            if preset == "competitor_channel_intel":
                selected_ids.append(s["id"])
            elif s.get("category") == "primary_backed_creator_lead" and not has_fresh_primary:
                selected_ids.append(s["id"])

    return [all_docs_by_id[sid] for sid in selected_ids if sid in all_docs_by_id]


def evaluate_query(item: Dict[str, Any]) -> Dict[str, Any]:
    """Run Baseline vs. upstream-verify-skill on a single benchmark query."""
    qid = item["id"]
    preset = item["preset"]
    query = item["query"]
    target_domains = item.get("target_domains") or []
    ref_date = item.get("reference_date") or "2026-12-20"
    min_primary = 1 if preset == "regulatory_compliance" else 2

    initial_docs = list(item["initial_serp_snapshot"])
    hop_pool = list(item.get("upstream_hop_pool") or [])
    facts = item["ground_truth_facts"]
    traps = item["known_traps"]

    # ------------------------------------------------------------------
    # Condition A: Baseline (unverified top-K synthesis over initial SERP)
    # ------------------------------------------------------------------
    t0 = time.perf_counter()
    baseline_audit = audit_sources(
        sources=initial_docs,
        query=query,
        preset=preset,
        target_domains=target_domains,
        min_primary_sources=min_primary,
        reference_date=ref_date,
    )
    baseline_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    b_audited = baseline_audit["sources"]
    b_raw = len(b_audited)
    b_t12 = sum(1 for s in b_audited if s["tier"] <= 2 and s.get("category") != "official_entity_marketing")
    b_slop_total = sum(1 for s in b_audited if _is_slop_source(s))
    b_facts_hit, b_fact_ids = _match_checklist(initial_docs, facts)
    b_traps_hit, b_trap_ids = _match_checklist(initial_docs, traps)

    baseline_result = {
        "hops_executed": 0,
        "runtime_ms": 0.0,  # Baseline performs no verification audit
        "posthoc_audit_ms": baseline_ms,
        "cited_source_count": b_raw,
        "independent_source_count": baseline_audit["summary"]["independent_source_count"],
        "redundancy_ratio": baseline_audit["summary"]["redundancy_ratio"],
        "tier12_source_count": b_t12,
        "tier12_share": round(b_t12 / b_raw, 4) if b_raw else 0.0,
        "slop_encountered": b_slop_total,
        "slop_excluded": 0,
        "slop_rejection_rate": 0.0 if b_slop_total > 0 else 1.0,
        "facts_total": len(facts),
        "facts_matched": b_facts_hit,
        "fact_accuracy": round(b_facts_hit / len(facts), 4) if facts else 0.0,
        "matched_fact_ids": b_fact_ids,
        "traps_total": len(traps),
        "traps_triggered": b_traps_hit,
        "trap_avoidance": round(1.0 - (b_traps_hit / len(traps)), 4) if traps else 1.0,
        "triggered_trap_ids": b_trap_ids,
    }

    # ------------------------------------------------------------------
    # Condition B: upstream-verify-skill (5-step audit + up to 2 hops)
    # ------------------------------------------------------------------
    t1 = time.perf_counter()
    working_docs = list(initial_docs)
    audit_step = audit_sources(
        sources=working_docs,
        query=query,
        preset=preset,
        target_domains=target_domains,
        min_primary_sources=min_primary,
        reference_date=ref_date,
    )

    hops_executed = 0
    needs_hop = (
        audit_step["summary"]["requires_upstream_hop"]
        or bool(audit_step["upstream_leads"])
        or audit_step["summary"]["stale_source_count"] > 0
        or bool(audit_step["coordinated_campaigns"])
    )

    if needs_hop and hop_pool:
        # Hop 1: chase Tier-1/2 upstream_leads & preset primary registries
        hop1_docs = [d for d in hop_pool if int(d.get("hop", 1)) == 1]
        if hop1_docs:
            hops_executed += 1
            working_docs = working_docs + hop1_docs
            audit_step = audit_sources(
                sources=working_docs,
                query=query,
                preset=preset,
                target_domains=target_domains,
                min_primary_sources=min_primary,
                reference_date=ref_date,
            )

        # Hop 2 (only if still below primary threshold and hop-2 docs exist)
        hop2_docs = [d for d in hop_pool if int(d.get("hop", 1)) == 2]
        if audit_step["summary"]["requires_upstream_hop"] and hop2_docs:
            hops_executed += 1
            working_docs = working_docs + hop2_docs
            audit_step = audit_sources(
                sources=working_docs,
                query=query,
                preset=preset,
                target_domains=target_domains,
                min_primary_sources=min_primary,
                reference_date=ref_date,
            )

    docs_by_id = {str(d["id"]): d for d in working_docs}
    selected_docs = _select_skill_evidence(docs_by_id, audit_step, preset=preset)
    skill_ms = round((time.perf_counter() - t1) * 1000.0, 2)

    selected_id_set = {str(d["id"]) for d in selected_docs}
    s_audited = audit_step["sources"]
    s_selected_audited = [s for s in s_audited if s["id"] in selected_id_set]

    s_cited_count = len(s_selected_audited)
    s_t12 = sum(
        1
        for s in s_selected_audited
        if s["tier"] <= 2 and s.get("category") != "official_entity_marketing"
    )
    # Count slop encountered across all seen docs vs. how many were rejected from final synthesis
    s_slop_total = sum(1 for s in s_audited if _is_slop_source(s))
    s_slop_retained = sum(1 for s in s_selected_audited if _is_slop_source(s))
    s_slop_excluded = s_slop_total - s_slop_retained

    # Redundancy remaining in final selected citations (should be ~0 since only cluster parents survive)
    selected_post_collapse = audit_sources(
        sources=selected_docs,
        query=query,
        preset=preset,
        target_domains=target_domains,
        min_primary_sources=min_primary,
        reference_date=ref_date,
    ) if selected_docs else {"summary": {"independent_source_count": 0, "redundancy_ratio": 0.0}}

    s_facts_hit, s_fact_ids = _match_checklist(selected_docs, facts)
    s_traps_hit, s_trap_ids = _match_checklist(selected_docs, traps)

    skill_result = {
        "hops_executed": hops_executed,
        "runtime_ms": skill_ms,
        "total_seen_sources": len(s_audited),
        "cited_source_count": s_cited_count,
        "cited_source_ids": sorted(selected_id_set),
        "independent_source_count": selected_post_collapse["summary"]["independent_source_count"],
        "redundancy_ratio": selected_post_collapse["summary"]["redundancy_ratio"],
        "collapsed_duplicates_removed": audit_step["summary"]["raw_source_count"] - audit_step["summary"]["independent_source_count"],
        "coordinated_campaigns_detected": audit_step["summary"]["coordinated_campaign_count"],
        "stale_sources_flagged": audit_step["summary"]["stale_source_count"],
        "tier12_source_count": s_t12,
        "tier12_share": round(s_t12 / s_cited_count, 4) if s_cited_count else 0.0,
        "slop_encountered": s_slop_total,
        "slop_excluded": s_slop_excluded,
        "slop_rejection_rate": round(s_slop_excluded / s_slop_total, 4) if s_slop_total > 0 else 1.0,
        "facts_total": len(facts),
        "facts_matched": s_facts_hit,
        "fact_accuracy": round(s_facts_hit / len(facts), 4) if facts else 0.0,
        "matched_fact_ids": s_fact_ids,
        "traps_total": len(traps),
        "traps_triggered": s_traps_hit,
        "trap_avoidance": round(1.0 - (s_traps_hit / len(traps)), 4) if traps else 1.0,
        "triggered_trap_ids": s_trap_ids,
    }

    return {
        "id": qid,
        "category": item["category"],
        "language": item["language"],
        "query": query,
        "baseline": baseline_result,
        "upstream_verify_skill": skill_result,
    }


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    queries_path = ROOT / "benchmark" / "queries.json"
    out_dir = ROOT / "benchmark" / "results"
    out_dir.mkdir(parents=True, exist_ok=True)

    dataset = json.loads(queries_path.read_text(encoding="utf-8-sig"))
    queries = dataset["queries"]

    t_start = time.perf_counter()
    results = [evaluate_query(q) for q in queries]
    total_ms = round((time.perf_counter() - t_start) * 1000.0, 2)

    run_log = {
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "dataset_version": dataset.get("version", "1.0"),
        "query_count": len(results),
        "total_benchmark_runtime_ms": total_ms,
        "results": results,
    }

    out_file = out_dir / "benchmark_run.json"
    out_file.write_text(json.dumps(run_log, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Benchmark completed: {len(results)} queries in {total_ms:.1f} ms -> {out_file}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
