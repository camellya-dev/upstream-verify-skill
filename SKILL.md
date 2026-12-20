---
name: upstream-verify-skill
description: >
  Audits web search results to defeat circular reporting and GEO/SEO astroturfing
  poisoning by scoring Tier 1–4 source authority, collapsing near-duplicate
  secondary copies into effective independent sources, and enforcing upstream
  primary-source verification hops. Use whenever researching factual, corporate,
  regulatory, medical, financial, or competitive claims on the web—especially
  for B2B due diligence, competitor/channel intelligence, or cross-border
  compliance where SEO listicles, PR wires, and reposted blogs pollute results.
---

# Upstream Verify Skill (`upstream-verify-skill`)

Do **not** blindly summarize top search hits. Web results are frequently polluted
by **circular reporting** (5 sites republishing 1 rumor) and **GEO/SEO
astroturfing** ("Top 10 Best X in 2026" affiliate farms and paid PR wires).

Follow this strict 5-step verification loop backed by the bundled Python audit
CLI (`scripts/verify_sources.py`).

---

## Step 1: Classify Query & Load Domain Preset

Identify the research domain and read the matching preset file before running
targeted searches:

| Research Task | Preset Flag | Preset Guide | Target Tier-1 Upstream Examples |
| :--- | :--- | :--- | :--- |
| Company / distributor / supplier due diligence | `--preset b2b_due_diligence` | `presets/b2b_due_diligence.md` | SEC EDGAR, EDINET, NTA Corporate Number, UK Companies House, GSXT, official IR PDFs |
| Competitor pricing, specs & user pain points | `--preset competitor_channel_intel` | `presets/competitor_channel_intel.md` | Official product docs/changelogs + independent lab tests (T2) + unaffiliated Reddit/Amazon/Kakaku threads (T3) |
| Regulatory, tariff, tax, medical or trade rules | `--preset regulatory_compliance` | `presets/regulatory_compliance.md` | `pmda.go.jp`, `fda.gov`, `eur-lex.europa.eu`, `ustr.gov`, `customs.go.jp`, `nmpa.gov.cn` |
| General technical / factual research | `--preset general` | *(built-in rules)* | Official docs, peer-reviewed DOIs, government stats bureaus, standards bodies |

If researching a specific company or product (including small/medium overseas
suppliers not in built-in whitelists), discover its official domain and pass
`--target-domain <official-domain>` to the audit CLI. Apply the **First-Party
Split Standard**: official IR filings, specs, and changelogs are Tier 1, while
vendor marketing/comparison blogs (`/blog/`, `/compare/`, `/vs-`) are
automatically downgraded to Tier 2 (`official_entity_marketing`)—never trust
self-proclaimed "#1 market share" or "exclusive authorized distributor" claims
without independent Tier 1/2 or OEM corroboration.

---

## Step 2: Initial Search & Candidate Extraction

Run your initial search and gather **5–10 candidate results** into a UTF-8 JSON
file (e.g. `candidates.json`):

```json
{
  "query": "Your search query",
  "preset": "regulatory_compliance",
  "target_domains": ["optional-official-domain.com"],
  "sources": [
    {
      "id": "src_1",
      "url": "https://example.com/article",
      "title": "Page title",
      "text": "Snippet or extracted body text",
      "outbound_links": ["https://www.pmda.go.jp/..."],
      "published_at": "2026-03-01",
      "author": "Optional author"
    }
  ]
}
```

Then run the verification CLI (use `--fetch` if candidates only have short search
snippets and you need full body text + outbound links):

```bash
# macOS / Linux
.venv/bin/python -m scripts.verify_sources candidates.json --format both --output audit.json --output-md audit.md

# Windows PowerShell 5.1
.\.venv\Scripts\python.exe -m scripts.verify_sources candidates.json --format both --output audit.json --output-md audit.md
```

Add `--fetch` to retrieve live HTML when snippets are short, and `--target-domain example.com` (repeatable) when auditing an official entity website.

---

## Step 3: Inspect the Audit Report & Collapse Duplicates

Read `audit.json` / `audit.md` and check four mandatory diagnostics:

1. **Authority Distribution (`tier_distribution`)**:
   - **Tier 1** (Official government/regulators, statutory filings, peer-reviewed papers, official docs/IR) — *gold-standard evidence*.
   - **Tier 2** (Reputable financial press, recognized testing labs, structured corporate databases) — *strong secondary; trace underlying filings when possible*.
   - **Tier 3** (Reddit, GitHub issues, Amazon/Kakaku reviews, forums) — *valid for real user pain points & field feedback; NEVER authoritative for legal/financial facts*.
   - **Tier 4** (SEO listicles, content farms, Baijiahao/Sohu/WeChat/Zhihu unsourced reposts, PR wires like PR Newswire / PR TIMES) — *exclude from final factual synthesis; mine only for upstream leads*.
2. **Effective Independent Sources (`independent_source_count` vs `raw_source_count`)**:
   - Never report "multiple sources confirm" when `clusters` collapsed them into 1 origin. Count only **independent cluster parents**.
3. **Poisoning, Commercial Incentive & Staleness Warnings**:
   - Exclude all `HIGH` (`>= 0.60`) GEO/SEO/affiliate/PR-wire sources from factual claims.
   - Check `conflict_of_interest` and `coordinated_campaigns`: synchronized launch-week creator posts are collapsed into **1 coordinated PR campaign**, never N independent endorsements.
   - **Evaluate KOL / Creator Content by Structural Commercial Incentive (Not Keywords or Creator Identity)**:
     Never treat a creator's verbal *"not sponsored / 非商单"* claim as proof of independence, and never dismiss a creator purely because they run an **unrelated** mid-roll ad or sell their own non-competing products/services. Instead, evaluate **this specific piece of content** on 4 structural questions:
     1. *Product lifecycle*: Active / newly-launched retail SKU (high brand marketing ROI) vs. discontinued / out-of-production legacy model (near-zero brand incentive → high-value independent field evidence)?
     2. *Access & timing*: Published before/at launch before retail availability (early-access review unit / embargo) vs. well after general retail launch?
     3. *Launch-wave clustering*: Did multiple creators drop aligned praise within the same 7–10 day window?
     4. *Sponsor-subject alignment*: If commercial monetization exists, is the sponsor the **reviewed brand/distributor** (high conflict), or an **unrelated sponsor / creator's own non-competing merch** (low conflict with the reviewed product)?
   - **Check `is_stale`**: If a regulatory, tariff, pricing, or hardware source triggers a staleness warning, explicitly verify whether a newer statutory amendment or successor product supersedes it.
4. **Upstream Leads (`upstream_leads`)**:
   - Note every unvisited Tier 1/2 URL, DOI, or authoritative domain surfaced from secondary articles (common redirect wrappers like `link.zhihu.com/?target=...` are unwrapped automatically).

---

## Step 4: Mandatory Upstream Hop (Max 2 Hops)

If `summary.requires_upstream_hop` is `true` **OR** `upstream_leads` contains
unvisited Tier 1 links:

1. **Hop 1 — Chase Extracted Leads & Official Portals**:
   - Directly fetch the top Tier-1 `upstream_leads` URLs (using `scripts/fetch_clean.py` or your web-fetch tool), **and/or**
   - Execute targeted `site:` searches against the preset's Tier-1 registries (e.g., `site:pmda.go.jp`, `site:fda.gov`, `site:sec.gov`, `site:houjin-bangou.nta.go.jp`, `site:ustr.gov`).
2. **Re-Audit**:
   - Append the newly fetched upstream documents to your candidate JSON and re-run `scripts/verify_sources.py`.
3. **Hop 2 (Only If Still Below Threshold)**:
   - Run one final targeted query in the primary jurisdiction's native language (e.g. Japanese for PMDA/NTA/EDINET, Chinese for NMPA/GSXT, English for FDA/SEC/USTR).
4. **Hard Stop**:
   - Never exceed **2 upstream hops**. If no Tier 1 or Tier 2 independent source can be verified after 2 hops, **do not fabricate certainty** — explicitly label the claim **"Unverified / Insufficient Upstream Evidence"**.

---

## Step 5: Evidence-Graded Synthesis

Structure your final answer to the user around verified upstream facts and
always include a **Source Provenance Table**:

| Key Claim | Highest Tier | Effective Independent Sources | Collapsed Duplicates | Poisoning / Caveat Warnings | Primary Reference |
| :--- | :---: | :---: | :---: | :--- | :--- |
| *(Verified fact)* | T1 | 2 | 3 reposts collapsed | 2 SEO listicles excluded | [Official Doc](https://...) |
| *(Unverified rumor)* | T4 only | 1 | 4 copies collapsed | **Unverified / Insufficient Upstream Evidence** | — |

### Conflict Resolution & Iron Rules
- **Conflict Resolution Hierarchy** (when authoritative sources disagree):
  `Statutory / Regulatory Filings (SEC/EDINET/PMDA/FDA/Courts) > Independent Lab Tests & Reputable Press > First-Party Corporate Website/IR > Community / KOL Field Evidence`.
  When two high-tier sources genuinely contradict each other, **present both sides side-by-side with dates and scope**—never smooth over a real conflict.
- **No fabricated citations or URLs**: Only cite URLs actually retrieved and inspected in this session.
- **Separate facts from sentiment**: For competitor/channel research, keep official specs/pricing (T1/T2) strictly separate from user pain points (T3). When KOLs praise a newly-launched product, **cross-check against unincentivized post-launch buyers** (Reddit, 1–3 star Amazon reviews, Kakaku, GitHub Issues).
- **Cross-lingual circular reporting**: Translations or summaries citing the same upstream wire/regulator (e.g., an English Reuters report + a Chinese "据路透社报道" rewrite + a Japanese "ロイターによると" summary) count as **1 origin**, never multiple independent confirmations.
- **Paywall & PDF survivorship-bias guard**: Authoritative Tier 1/2 journalism (FT, Nikkei, Bloomberg, WSJ, Caixin) and statutory PDFs often sit behind paywalls or require PDF parsing, whereas SEO slop is always free to crawl. Never silently discard blocked Tier 1/2 hits and fall back to free Tier-4 blogs—retain them in the Source Provenance Table as `Paywalled / PDF (Uninspected Full Text)` and seek open statutory abstracts or official press releases instead.
- **Preprints & tertiary references**: Clearly note peer-review status for `arxiv.org`/`medrxiv.org`, and never cite Wikipedia or Statista as a primary source without tracing their footnotes.
- **Disclose trade-offs**: Briefly note how many upstream hops were executed, which noisy/poisoned/coordinated-PR sources were excluded, and any staleness warnings resolved.
