"""Unified CLI & library pipeline for auditing candidate web sources.

Takes a JSON list (or envelope object) of search results / fetched pages and:
  1. Optionally fetches missing page bodies via ``fetch_clean.fetch_and_extract``.
  2. Classifies every source into Tier 1–4 authority via ``source_tier``.
  3. Scores GEO / SEO astroturfing risk via ``poison_detector``.
  4. Collapses near-duplicate & co-citing copies into independent origin
     clusters and extracts prioritized ``upstream_leads`` via ``origin_collapse``.
  5. Emits a structured JSON audit report and/or Markdown summary table.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from scripts.fetch_clean import fetch_and_extract
from scripts.origin_collapse import collapse_sources, parse_timestamp
from scripts.poison_detector import has_commercial_seeding_signal, score_poison_risk
from scripts.source_tier import SourceTierResult, classify_source


# Preset-aware freshness thresholds (days) before raising a staleness warning
STALE_THRESHOLD_DAYS = {
    "regulatory_compliance": 540,      # ~18 months (rules/tariffs/deadlines amend frequently)
    "competitor_channel_intel": 540,   # ~18 months (hardware/pricing generations change)
    "b2b_due_diligence": 730,          # ~24 months (annual filings / corporate status changes)
    "general": 1095,                   # ~36 months
}


def _enrich_with_fetch(
    sources: Sequence[Dict[str, Any]],
    fetch_all: bool = False,
    min_text_len: int = 120,
    timeout: int = 15,
) -> List[Dict[str, Any]]:
    """Optionally fetch full HTML content for sources lacking full body text."""
    enriched: List[Dict[str, Any]] = []
    for item in sources:
        doc = dict(item)
        url = str(doc.get("url") or "").strip()
        existing_text = str(doc.get("text") or doc.get("snippet") or "").strip()
        should_fetch = bool(url) and (fetch_all or len(existing_text) < min_text_len)
        if should_fetch:
            fetched = fetch_and_extract(url, timeout=timeout)
            if not fetched.error:
                if fetched.title and not doc.get("title"):
                    doc["title"] = fetched.title
                if fetched.text:
                    doc["text"] = fetched.text
                if fetched.outbound_links:
                    existing_links = list(doc.get("outbound_links") or [])
                    merged = list(dict.fromkeys(existing_links + fetched.outbound_links))
                    doc["outbound_links"] = merged
                if fetched.published_at and not doc.get("published_at"):
                    doc["published_at"] = fetched.published_at
                if fetched.author and not doc.get("author"):
                    doc["author"] = fetched.author
                if fetched.canonical_url:
                    doc["canonical_url"] = fetched.canonical_url
            else:
                doc["fetch_error"] = fetched.error
        enriched.append(doc)
    return enriched


def audit_sources(
    sources: Sequence[Dict[str, Any]],
    query: str = "",
    preset: Optional[str] = None,
    target_domains: Optional[Sequence[str]] = None,
    min_primary_sources: int = 2,
    fetch_missing: bool = False,
    fetch_all: bool = False,
    timeout: int = 15,
    reference_date: Optional[str] = None,
) -> Dict[str, Any]:
    """Run the complete Tier + Poison/Incentive + Staleness + Origin Collapse audit pipeline."""
    working_docs = (
        _enrich_with_fetch(sources, fetch_all=fetch_all, timeout=timeout)
        if (fetch_missing or fetch_all)
        else [dict(s) for s in sources]
    )

    effective_preset = preset or "general"
    stale_limit_days = STALE_THRESHOLD_DAYS.get(effective_preset, STALE_THRESHOLD_DAYS["general"])
    ref_dt = parse_timestamp(reference_date) if reference_date else datetime.now(timezone.utc)

    tier_map: Dict[str, SourceTierResult] = {}
    seeding_flags: Dict[str, bool] = {}
    audited_sources: List[Dict[str, Any]] = []
    tier_counts = {"tier_1": 0, "tier_2": 0, "tier_3": 0, "tier_4": 0}
    poison_counts = {"low": 0, "medium": 0, "high": 0}
    stale_count = 0

    for idx, doc in enumerate(working_docs):
        doc_id = str(doc.get("id") or f"src_{idx + 1}")
        doc["id"] = doc_id
        url = str(doc.get("url") or "")
        title = str(doc.get("title") or "")
        text = str(doc.get("text") or doc.get("snippet") or "")
        outbound = doc.get("outbound_links") or []
        author = doc.get("author")
        published_at = doc.get("published_at")

        tier_res = classify_source(
            url=url,
            title=title,
            text=text,
            outbound_links=outbound,
            target_domains=target_domains,
            preset=preset,
        )
        poison_res = score_poison_risk(
            url=url,
            title=title,
            text=text,
            outbound_links=outbound,
            author=author,
            published_at=published_at,
            tier_result=tier_res,
            target_domains=target_domains,
        )

        # Temporal staleness check
        pub_dt = parse_timestamp(published_at)
        age_days: Optional[int] = None
        is_stale = False
        stale_warning: Optional[str] = None
        if pub_dt is not None and ref_dt is not None:
            age_days = max((ref_dt - pub_dt).days, 0)
            if age_days > stale_limit_days:
                is_stale = True
                stale_count += 1
                stale_warning = (
                    f"Published {published_at} ({age_days} days old, exceeds {stale_limit_days}d "
                    f"freshness threshold for '{effective_preset}'); verify whether a newer amendment or model supersedes it."
                )

        tier_map[doc_id] = tier_res
        seeding_flags[doc_id] = has_commercial_seeding_signal(
            url=url, title=title, text=text, outbound_links=outbound
        )
        tier_counts[f"tier_{tier_res.tier}"] += 1
        poison_counts[poison_res.risk_level] += 1

        audited_sources.append(
            {
                "id": doc_id,
                "url": url,
                "domain": tier_res.domain,
                "title": title,
                "published_at": published_at,
                "age_days": age_days,
                "is_stale": is_stale,
                "stale_warning": stale_warning,
                "author": author,
                "tier": tier_res.tier,
                "tier_label": tier_res.tier_label,
                "authority_score": tier_res.authority_score,
                "category": tier_res.category,
                "tier_reasons": tier_res.reasons,
                "provenance_notes": tier_res.provenance_notes,
                "poison_risk_score": poison_res.poison_risk_score,
                "risk_level": poison_res.risk_level,
                "triggered_flags": poison_res.triggered_flags,
                "signal_breakdown": poison_res.signal_breakdown,
                "conflict_of_interest": poison_res.conflict_of_interest,
                "conflict_notes": poison_res.conflict_notes,
                **({"fetch_error": doc["fetch_error"]} if doc.get("fetch_error") else {}),
            }
        )

    collapse_report = collapse_sources(
        documents=working_docs,
        tier_results=tier_map,
        target_domains=target_domains,
        preset=preset,
        seeding_flags=seeding_flags,
    )

    # Map each source to its cluster_id and whether it is the cluster parent
    source_to_cluster: Dict[str, str] = {}
    parent_ids: set[str] = set()
    for cluster in collapse_report.clusters:
        parent_ids.add(cluster.parent_id)
        for mid in cluster.member_ids:
            source_to_cluster[mid] = cluster.cluster_id

    for entry in audited_sources:
        entry["cluster_id"] = source_to_cluster.get(entry["id"])
        entry["is_cluster_parent"] = entry["id"] in parent_ids

    # Compute verification verdict & recommended actions
    raw_count = collapse_report.raw_source_count
    indep_count = collapse_report.independent_source_count
    tier1_clusters = sum(1 for c in collapse_report.clusters if c.parent_tier == 1)
    tier12_clusters = sum(1 for c in collapse_report.clusters if c.parent_tier <= 2)
    tier1_leads = [l for l in collapse_report.upstream_leads if l.tier == 1]

    primary_share_indep = round(tier12_clusters / indep_count, 4) if indep_count > 0 else 0.0
    primary_share_raw = (
        round((tier_counts["tier_1"] + tier_counts["tier_2"]) / raw_count, 4)
        if raw_count > 0
        else 0.0
    )

    requires_upstream_hop = (
        tier12_clusters < min_primary_sources
        or (tier1_clusters == 0 and len(tier1_leads) > 0)
    )

    recommendations: List[str] = []
    if poison_counts["high"] > 0:
        recommendations.append(
            f"Exclude or heavily discount {poison_counts['high']} high-risk GEO/SEO poisoned source(s) from synthesis."
        )
    if collapse_report.coordinated_campaigns:
        recommendations.append(
            f"Coordinated PR / launch-wave seeding detected ({len(collapse_report.coordinated_campaigns)} campaign cluster(s)); "
            "treat synchronized creator reviews as 1 campaign and cross-check against unincentivized post-launch buyer feedback."
        )
    if stale_count > 0:
        recommendations.append(
            f"Staleness warning: {stale_count} source(s) exceed the '{effective_preset}' freshness window "
            f"({stale_limit_days}d). Verify whether newer regulatory amendments, filings, or product generations supersede them."
        )
    paywall_or_pdf_primary = [
        s["id"]
        for s in audited_sources
        if s["tier"] <= 2
        and (
            "401" in str(s.get("fetch_error", ""))
            or "403" in str(s.get("fetch_error", ""))
            or s["url"].lower().endswith(".pdf")
        )
    ]
    if paywall_or_pdf_primary:
        recommendations.append(
            f"Paywall / PDF survivorship-bias guard: Tier 1/2 source(s) [{', '.join(paywall_or_pdf_primary)}] "
            "may be paywalled or unparsed PDFs. Do NOT silently drop them in favor of free Tier-4 blogs; "
            "disclose uninspected full text or locate open official summaries."
        )
    if collapse_report.redundancy_ratio >= 0.25:
        dup_count = raw_count - indep_count
        recommendations.append(
            f"Circular reporting detected ({dup_count} duplicate/co-citing copy/copies collapsed; "
            f"count {indep_count} effective independent source(s), not {raw_count})."
        )
    if tier1_leads:
        top_leads = ", ".join(l.url for l in tier1_leads[:3])
        recommendations.append(
            f"Mandatory Upstream Hop: Fetch unvisited Tier-1 upstream lead(s): {top_leads}"
        )
    elif requires_upstream_hop:
        recommendations.append(
            f"Insufficient Tier 1/2 upstream coverage ({tier12_clusters} < threshold {min_primary_sources}). "
            "Run targeted site: searches against official registries/regulators or mark claims as Unverified."
        )
    else:
        recommendations.append(
            "Upstream evidence threshold met. Synthesize strictly from Tier 1/2 cluster parents and disclose any Tier 3/4 caveats."
        )

    return {
        "query": query,
        "preset": effective_preset,
        "target_domains": list(target_domains or []),
        "summary": {
            "raw_source_count": raw_count,
            "independent_source_count": indep_count,
            "redundancy_ratio": collapse_report.redundancy_ratio,
            "tier_distribution": tier_counts,
            "poison_distribution": poison_counts,
            "stale_source_count": stale_count,
            "coordinated_campaign_count": len(collapse_report.coordinated_campaigns),
            "tier1_independent_clusters": tier1_clusters,
            "tier12_independent_clusters": tier12_clusters,
            "primary_source_share_independent": primary_share_indep,
            "primary_source_share_raw": primary_share_raw,
            "requires_upstream_hop": requires_upstream_hop,
            "recommended_next_actions": recommendations,
        },
        "sources": audited_sources,
        "clusters": [c.to_dict() for c in collapse_report.clusters],
        "coordinated_campaigns": collapse_report.coordinated_campaigns,
        "upstream_leads": [l.to_dict() for l in collapse_report.upstream_leads],
        "pairwise_links": collapse_report.pairwise_links,
    }


def render_markdown_report(report: Dict[str, Any]) -> str:
    """Render an audit report dict into a clean, agent-ready Markdown summary."""
    summary = report["summary"]
    td = summary["tier_distribution"]
    pd = summary["poison_distribution"]

    lines: List[str] = []
    title_suffix = f" — `{report['query']}`" if report.get("query") else ""
    lines.append(f"# Upstream Source Verification Audit{title_suffix}")
    lines.append("")
    lines.append(f"- **Preset**: `{report.get('preset', 'general')}`")
    lines.append(
        f"- **Sources**: {summary['raw_source_count']} raw → "
        f"**{summary['independent_source_count']} effective independent** "
        f"(redundancy ratio: **{summary['redundancy_ratio']:.1%}**)"
    )
    lines.append(
        f"- **Authority Tiers**: T1={td['tier_1']} | T2={td['tier_2']} | T3={td['tier_3']} | T4={td['tier_4']} "
        f"(T1/T2 independent cluster share: **{summary['primary_source_share_independent']:.1%}**)"
    )
    lines.append(
        f"- **Poisoning Risk**: High={pd['high']} | Medium={pd['medium']} | Low={pd['low']}"
        + (f" | **Stale Sources**: {summary.get('stale_source_count', 0)}" if summary.get("stale_source_count") else "")
    )
    lines.append(
        f"- **Mandatory Upstream Hop Required**: **{'YES' if summary['requires_upstream_hop'] else 'NO'}**"
    )
    lines.append("")

    # Recommended actions
    lines.append("## Recommended Actions")
    for act in summary["recommended_next_actions"]:
        lines.append(f"- {act}")
    lines.append("")

    # Source provenance table
    lines.append("## Audited Sources")
    lines.append("| ID | Tier | Domain | Cluster | Parent? | Poison / Conflict | Flags / Notes |")
    lines.append("| :--- | :---: | :--- | :---: | :---: | :---: | :--- |")
    for src in report["sources"]:
        notes_parts = list(src["triggered_flags"][:2])
        if src.get("is_stale"):
            notes_parts.append(f"STALE ({src.get('published_at')})")
        flags_preview = "; ".join(notes_parts) if notes_parts else "Clean"
        flags_preview = flags_preview.replace("|", "\\|")
        parent_mark = "Yes" if src.get("is_cluster_parent") else "Duplicate"
        coi = src.get("conflict_of_interest", "low")
        risk_str = f"{src['risk_level'].upper()} ({src['poison_risk_score']:.2f}) / COI:{coi}"
        lines.append(
            f"| `{src['id']}` | T{src['tier']} | `{src['domain']}` | "
            f"`{src.get('cluster_id') or '-'}` | {parent_mark} | {risk_str} | {flags_preview} |"
        )
    lines.append("")

    # Coordinated PR campaigns
    if report.get("coordinated_campaigns"):
        lines.append("## Coordinated PR / Launch-Wave Campaigns Detected")
        for camp in report["coordinated_campaigns"]:
            lines.append(f"- **`{camp['cluster_id']}`** [{', '.join(camp['member_ids'])}]: {camp['note']}")
        lines.append("")

    # Collapsed clusters
    multi_clusters = [c for c in report["clusters"] if c["collapsed_duplicate_count"] > 0]
    if multi_clusters:
        lines.append("## Collapsed Circular / Duplicate Clusters")
        for c in multi_clusters:
            reasons = ", ".join(c["collapse_reasons"]) if c["collapse_reasons"] else "similarity"
            lines.append(
                f"- **`{c['cluster_id']}`** (Parent: `{c['parent_id']}` / T{c['parent_tier']} `{c['parent_domain']}`) "
                f"collapsed **{c['collapsed_duplicate_count']}** duplicate(s) "
                f"[{', '.join(c['member_ids'])}] — reasons: `{reasons}`"
            )
        lines.append("")

    # Upstream leads
    if report["upstream_leads"]:
        lines.append("## Prioritized Upstream Leads (Fetch Next)")
        lines.append("| Tier | Domain | URL | Cited By | Type |")
        lines.append("| :---: | :--- | :--- | :---: | :--- |")
        for lead in report["upstream_leads"][:10]:
            cited_str = ", ".join(lead["cited_by_ids"])
            lines.append(
                f"| T{lead['tier']} | `{lead['domain']}` | {lead['url']} | {cited_str} | `{lead['source_type']}` |"
            )
        lines.append("")

    return "\n".join(lines).strip() + "\n"


def _load_input_payload(input_path: Optional[str]) -> Dict[str, Any]:
    """Load JSON input from a file path or stdin (UTF-8 / UTF-8-BOM safe)."""
    if input_path and input_path != "-":
        raw_text = Path(input_path).read_text(encoding="utf-8-sig")
    else:
        raw_text = sys.stdin.read().lstrip("\ufeff")

    data = json.loads(raw_text)
    if isinstance(data, list):
        return {"sources": data}
    if isinstance(data, dict):
        sources = data.get("sources")
        if sources is None:
            sources = data.get("results", [])
        return {
            "query": data.get("query", ""),
            "preset": data.get("preset"),
            "target_domains": data.get("target_domains") or [],
            "sources": sources,
        }
    raise ValueError("Input JSON must be either a list of source objects or an envelope object with 'sources'.")


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="verify_sources",
        description="Audit candidate web sources for authority tier, circular reporting, and GEO/SEO poisoning.",
    )
    parser.add_argument(
        "input",
        nargs="?",
        default="-",
        help="Path to input JSON file (or '-' for stdin).",
    )
    parser.add_argument("--query", default=None, help="Optional query string for report metadata.")
    parser.add_argument(
        "--preset",
        choices=["general", "b2b_due_diligence", "competitor_channel_intel", "regulatory_compliance"],
        default=None,
        help="Optional domain preset.",
    )
    parser.add_argument(
        "--target-domain",
        action="append",
        dest="target_domains",
        default=None,
        help="Official domain of the researched entity (repeatable, e.g. --target-domain keyence.com).",
    )
    parser.add_argument(
        "--min-primary",
        type=int,
        default=2,
        help="Minimum Tier 1/2 independent clusters required before skipping upstream hops (default: 2).",
    )
    parser.add_argument(
        "--fetch",
        action="store_true",
        help="Fetch live HTML for sources with missing or short body text.",
    )
    parser.add_argument(
        "--fetch-all",
        action="store_true",
        help="Fetch live HTML for all input URLs.",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=15,
        help="HTTP timeout in seconds when --fetch/--fetch-all is used (default: 15).",
    )
    parser.add_argument(
        "--format",
        choices=["json", "markdown", "md", "both"],
        default="json",
        help="Output format (default: json).",
    )
    parser.add_argument(
        "--output",
        default=None,
        help="Optional output file path (written as UTF-8).",
    )
    parser.add_argument(
        "--output-md",
        default=None,
        help="Optional Markdown output file path (useful with --format both).",
    )
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    # Ensure clean UTF-8 I/O on Windows PowerShell 5.1
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")
    if hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8")

    parser = build_arg_parser()
    args = parser.parse_args(argv)

    try:
        payload = _load_input_payload(args.input)
    except Exception as exc:  # noqa: BLE001
        print(f"Error loading input JSON: {exc}", file=sys.stderr)
        return 2

    query = args.query if args.query is not None else payload.get("query", "")
    preset = args.preset if args.preset is not None else payload.get("preset")
    target_domains = list(payload.get("target_domains") or [])
    if args.target_domains:
        target_domains.extend(args.target_domains)

    report = audit_sources(
        sources=payload.get("sources") or [],
        query=query,
        preset=preset,
        target_domains=target_domains,
        min_primary_sources=args.min_primary,
        fetch_missing=args.fetch,
        fetch_all=args.fetch_all,
        timeout=args.timeout,
    )

    json_str = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    md_str = render_markdown_report(report)

    if args.format == "json":
        if args.output:
            Path(args.output).write_text(json_str, encoding="utf-8")
        else:
            sys.stdout.write(json_str)
    elif args.format in ("markdown", "md"):
        if args.output:
            Path(args.output).write_text(md_str, encoding="utf-8")
        else:
            sys.stdout.write(md_str)
    else:  # both
        if args.output:
            Path(args.output).write_text(json_str, encoding="utf-8")
        else:
            sys.stdout.write(json_str)
        if args.output_md:
            Path(args.output_md).write_text(md_str, encoding="utf-8")
        else:
            sys.stdout.write("\n---\n\n")
            sys.stdout.write(md_str)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
