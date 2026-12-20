"""Full-HTML Live Web End-to-End Audit across all 50 real-world queries.

Reads ``benchmark/results/live_urls_manifest.json`` (extracted from the 96 live
web searches across all 50 queries in ``benchmark/live_queries.json``), fetches
every unique live URL over real HTTP(S) using ``scripts.fetch_clean.fetch_and_extract``
(with concurrent worker pool + disk cache), and executes the complete
``scripts.verify_sources.audit_sources`` pipeline (Tier 1-4 classification,
GEO/SEO/affiliate/commercial-incentive detection, origin collapse & coordinated
PR-wave clustering, staleness check, and paywall/PDF survivorship-bias guard)
for BOTH Baseline and Skill (Baseline + Hop 1) on every single one of the 50 queries.

Outputs:
  - ``benchmark/results/live_html_cache.json`` (real HTTP fetch results per URL)
  - ``benchmark/results/live_html_audit.json`` (full per-query audit_sources output)
"""

from __future__ import annotations

import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.fetch_clean import fetch_and_extract
from scripts.verify_sources import audit_sources

MANIFEST_PATH = ROOT / "benchmark" / "results" / "live_urls_manifest.json"
CACHE_PATH = ROOT / "benchmark" / "results" / "live_html_cache.json"
AUDIT_OUT_PATH = ROOT / "benchmark" / "results" / "live_html_audit.json"
QUERIES_PATH = ROOT / "benchmark" / "live_queries.json"


def _fetch_one(redirect_url: str, display_domain: str, timeout: int = 12) -> Tuple[str, Dict[str, Any]]:
    t0 = time.perf_counter()
    doc = fetch_and_extract(redirect_url, timeout=timeout, max_text_chars=12000)
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)

    resolved = doc.final_url or ""
    if not resolved or "vertexaisearch.cloud.google.com" in resolved:
        effective_url = f"https://{display_domain}/"
        resolved_ok = False
    else:
        effective_url = resolved
        resolved_ok = True

    is_pdf = bool(
        "pdf" in (doc.content_type or "").lower()
        or effective_url.lower().endswith(".pdf")
        or "[PDF document" in (doc.text or "")
    )
    ok_html = bool(doc.error is None and not is_pdf and len((doc.text or "").strip()) >= 80)

    record = {
        "redirect_url": redirect_url,
        "display_domain": display_domain,
        "effective_url": effective_url,
        "resolved_final_url": resolved_ok,
        "status_code": doc.status_code,
        "content_type": doc.content_type,
        "is_pdf": is_pdf,
        "ok_html": ok_html,
        "error": doc.error,
        "title": doc.title,
        "author": doc.author,
        "published_at": doc.published_at,
        "canonical_url": doc.canonical_url,
        "text_chars": len(doc.text or ""),
        "outbound_link_count": len(doc.outbound_links or []),
        "outbound_links": (doc.outbound_links or [])[:60],
        "text": doc.text or "",
        "fetch_ms": elapsed_ms,
    }
    return redirect_url, record


def _build_audit_docs(citations: List[Dict[str, Any]], cache: Dict[str, Dict[str, Any]], prefix: str) -> List[Dict[str, Any]]:
    docs: List[Dict[str, Any]] = []
    seen_urls = set()
    for idx, cite in enumerate(citations, 1):
        rurl = cite["redirect_url"]
        rec = cache.get(rurl)
        if not rec:
            continue
        eff_url = rec["effective_url"]
        # Deduplicate exact identical resolved URLs within a single phase while keeping distinct articles
        dedup_key = eff_url if rec["resolved_final_url"] else f"{eff_url}#rank{cite['rank']}"
        if dedup_key in seen_urls:
            continue
        seen_urls.add(dedup_key)
        doc_item: Dict[str, Any] = {
            "id": f"{prefix}_{idx}",
            "url": eff_url,
            "title": rec.get("title") or "",
            "text": rec.get("text") or "",
            "outbound_links": rec.get("outbound_links") or [],
            "published_at": rec.get("published_at"),
            "author": rec.get("author"),
            "status_code": rec.get("status_code"),
            "ok_html": rec.get("ok_html", False),
            "is_pdf": rec.get("is_pdf", False),
        }
        if rec.get("error"):
            doc_item["fetch_error"] = rec["error"]
        docs.append(doc_item)
    return docs


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    queries = json.loads(QUERIES_PATH.read_text(encoding="utf-8-sig"))["queries"]

    cache: Dict[str, Dict[str, Any]] = {}
    if CACHE_PATH.exists():
        cache = json.loads(CACHE_PATH.read_text(encoding="utf-8"))

    # Collect unique (redirect_url -> display_domain) pairs
    to_fetch: Dict[str, str] = {}
    for phase in ("baseline", "hop1"):
        for qrec in manifest[phase].values():
            for cite in qrec["citations"]:
                u = cite["redirect_url"]
                if u not in cache and u not in to_fetch:
                    to_fetch[u] = cite["display_domain"]

    total_unique = len(cache) + len(to_fetch)
    print(f"Live HTML Fetch: {len(cache)} cached, {len(to_fetch)} to fetch ({total_unique} total unique URLs)", flush=True)

    t_start = time.perf_counter()
    if to_fetch:
        done = 0
        ok_cnt = 0
        pdf_cnt = 0
        err_cnt = 0
        with ThreadPoolExecutor(max_workers=16) as pool:
            futs = {
                pool.submit(_fetch_one, u, dom, 12): u
                for u, dom in to_fetch.items()
            }
            for fut in as_completed(futs):
                u, rec = fut.result()
                cache[u] = rec
                done += 1
                if rec["ok_html"]:
                    ok_cnt += 1
                elif rec["is_pdf"]:
                    pdf_cnt += 1
                else:
                    err_cnt += 1
                if done % 50 == 0 or done == len(to_fetch):
                    elapsed = time.perf_counter() - t_start
                    print(
                        f"  [{done}/{len(to_fetch)}] elapsed={elapsed:.1f}s | ok_html={ok_cnt} pdf={pdf_cnt} err/blocked={err_cnt}",
                        flush=True,
                    )
                    # Incremental checkpoint every 100 URLs
                    if done % 100 == 0 or done == len(to_fetch):
                        CACHE_PATH.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")

    # Compute overall fetch telemetry
    all_recs = list(cache.values())
    fetch_stats = {
        "total_unique_urls": len(all_recs),
        "http_200_html_extracted": sum(1 for r in all_recs if r["ok_html"]),
        "http_200_pdf_detected": sum(1 for r in all_recs if r["is_pdf"]),
        "http_4xx_5xx_blocked": sum(1 for r in all_recs if r.get("status_code") and r["status_code"] >= 400),
        "timeout_or_network_error": sum(1 for r in all_recs if r.get("error") and not r.get("status_code")),
        "short_or_js_empty_page": sum(1 for r in all_recs if not r["ok_html"] and not r["is_pdf"] and not r.get("error")),
        "total_extracted_chars": sum(r.get("text_chars", 0) for r in all_recs),
        "total_outbound_links_extracted": sum(r.get("outbound_link_count", 0) for r in all_recs),
        "pages_with_published_date": sum(1 for r in all_recs if r.get("published_at")),
    }
    print("\nFetch Telemetry:", json.dumps(fetch_stats, indent=2), flush=True)

    # Run full audit_sources() pipeline for ALL 50 queries (Baseline vs. Skill)
    print("\nRunning full audit_sources() pipeline across all 50 live queries...", flush=True)
    t_audit = time.perf_counter()
    per_query_audits: List[Dict[str, Any]] = []

    for q in queries:
        qid = q["id"]
        preset = q["preset"]
        target_domains = q.get("target_domains") or []

        b_entry = manifest["baseline"][qid]
        h_entry = manifest["hop1"].get(qid)

        b_docs = _build_audit_docs(b_entry["citations"], cache, "b")
        h_docs = _build_audit_docs(h_entry["citations"], cache, "h") if h_entry else []

        # Deduplicate combined docs by resolved URL (keep baseline first, append new hop1 URLs)
        seen_combined = {d["url"] for d in b_docs}
        combined_docs = list(b_docs)
        for hd in h_docs:
            if hd["url"] not in seen_combined:
                seen_combined.add(hd["url"])
                combined_docs.append(hd)

        t0 = time.perf_counter()
        b_audit = audit_sources(
            b_docs,
            query=q["query"],
            preset=preset,
            target_domains=target_domains,
        )
        s_audit = audit_sources(
            combined_docs,
            query=q["query"],
            preset=preset,
            target_domains=target_domains,
        )
        audit_ms = round((time.perf_counter() - t0) * 1000.0, 2)

        per_query_audits.append(
            {
                "id": qid,
                "category": q["category"],
                "language": q["language"],
                "preset": preset,
                "query": q["query"],
                "hop_query": h_entry["query"] if h_entry else None,
                "hops_executed": 1 if h_entry else 0,
                "target_domains": target_domains,
                "local_audit_ms": audit_ms,
                "baseline_fetch_counts": {
                    "total_urls": len(b_docs),
                    "ok_html": sum(1 for d in b_docs if d["ok_html"]),
                    "pdf": sum(1 for d in b_docs if d["is_pdf"]),
                    "failed": sum(1 for d in b_docs if d.get("fetch_error")),
                },
                "skill_fetch_counts": {
                    "total_urls": len(combined_docs),
                    "ok_html": sum(1 for d in combined_docs if d["ok_html"]),
                    "pdf": sum(1 for d in combined_docs if d["is_pdf"]),
                    "failed": sum(1 for d in combined_docs if d.get("fetch_error")),
                },
                "baseline_audit": b_audit,
                "skill_audit": s_audit,
            }
        )

    audit_elapsed = time.perf_counter() - t_audit
    print(f"Audited all 50 queries in {audit_elapsed:.2f}s", flush=True)

    payload = {
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "query_count": len(per_query_audits),
        "fetch_telemetry": fetch_stats,
        "results": per_query_audits,
    }
    AUDIT_OUT_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saved full audit log to {AUDIT_OUT_PATH}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
