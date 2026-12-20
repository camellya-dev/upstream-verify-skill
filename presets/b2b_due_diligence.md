# Preset: Overseas B2B Prospect & Distributor Due Diligence (`b2b_due_diligence`)

> **Goal**: Penetrate shell companies, inflated distributor pitches, and paid PR
> wires to verify legal existence, ownership, financial scale, trade history,
> and sanctions/litigation status from statutory primary registries.

---

## 1. CLI Invocation

```bash
.venv/bin/python -m scripts.verify_sources candidates.json \
  --preset b2b_due_diligence \
  --target-domain <prospect-official-domain> \
  --min-primary 2 \
  --format both
```

*(Always pass `--target-domain` for the prospect's own website—especially for
small/medium overseas companies not in built-in domain whitelists—so it is not
misclassified as Tier 4 junk. Apply the **First-Party Split Standard**: accept
basic corporate info/specs/filings as first-party T1, but NEVER accept
self-praising claims like "#1 share" or "exclusive distributor" without
independent statutory or OEM corroboration.)*

---

## 2. Target Tier-1 Statutory Registries by Jurisdiction

| Jurisdiction | Primary Registry / Filing Portal (Tier 1) | What to Verify |
| :--- | :--- | :--- |
| **Japan (JP)** | `houjin-bangou.nta.go.jp` (National Tax Agency Corporate Number)<br>`disclosure2.edinet-fsa.go.jp` (FSA EDINET securities reports)<br>`jpx.co.jp` (Tokyo Stock Exchange disclosures)<br>`pmda.go.jp` (if medical/DMAH license holder) | Legal corporate number (法人番号), registered address, history of name/location changes, statutory Yuho (有価証券報告書) revenue & subsidiaries |
| **United States (US)** | `sec.gov` (EDGAR 10-K / 20-F / 8-K)<br>`sam.gov` / `treasury.gov` (OFAC SDN sanctions)<br>`bis.gov` (Entity List / export controls)<br>`fda.gov` (Establishment Registration if medical/food) | Audited financials, beneficial ownership, active federal/export sanctions, FDA importer/distributor registration |
| **United Kingdom & EU** | `find-and-update.company-information.service.gov.uk` (Companies House)<br>`e-justice.europa.eu` / national commercial registers<br>`ec.europa.eu` (EU sanctions map) | Incorporation date, active vs. dissolved status, filing defaults, PSC (Persons with Significant Control), directors |
| **China & Hong Kong** | `gsxt.gov.cn` (National Enterprise Credit Info Publicity System)<br>`cninfo.com.cn` / `sse.com.cn` / `szse.cn` / `hkexnews.hk`<br>`customs.gov.cn` | Unified Social Credit Code (统一社会信用代码), paid-in vs. subscribed capital, administrative penalties, listed annual reports |
| **Global Trade / Secondary (Tier 2)** | `opencorporates.com`, `dnb.com`, `tdb.co.jp` (Teikoku Databank), `tsr-net.co.jp`, `qichacha.com`, `tianyancha.com`, `importyeti.com`, `panjiva.com` | Useful cross-checks & bill-of-lading leads; **must** corroborate critical legal/financial facts against Tier-1 registries above |

---

## 3. Targeted Upstream Hop Search Templates

- **Japan**: `site:houjin-bangou.nta.go.jp "<会社名>"` or `site:edinet-fsa.go.jp "<会社名>"`
- **US Listed**: `site:sec.gov "<Company Name>" "10-K" OR "20-F"`
- **UK**: `site:find-and-update.company-information.service.gov.uk "<Company Name>"`
- **Sanctions / Export Control**: `site:treasury.gov OR site:bis.gov "<Company Name>"`
- **Official IR**: `site:<prospect-domain> ("annual report" OR "investor" OR "有価証券報告書" OR "決算短信")`

---

## 4. Common Traps to Flag & Exclude

1. **Paid PR Wires as "Independent Coverage"**: `prnewswire.com`, `businesswire.com`, `prtimes.jp`, `atpress.ne.jp` are self-published by the company. Collapse all syndicated copies to 0 independent verifications.
2. **Scraped Directory Clones**: Dozens of auto-generated B2B directories (e.g., anonymous "Zoom/Rocket/Signal" scrape clones) copy identical employee/revenue estimates from one stale source—never count them as independent confirmations.
3. **Self-Claimed "Authorized Exclusive Distributor"**: Verify authorization on the **upstream OEM's official website** (`site:<oem-domain> distributor OR partner`) rather than trusting the distributor's own landing page.
4. **Virtual Office / Newly Registered Shell**: Always check incorporation date and registered address in the statutory registry before quoting years-in-business claims from marketing brochures.
