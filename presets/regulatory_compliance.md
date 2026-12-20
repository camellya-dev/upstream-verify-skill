# Preset: Cross-Border Regulatory & Trade Compliance (`regulatory_compliance`)

> **Goal**: Trace every legal, medical-device, customs, tariff, tax, or data
> compliance claim directly to official statutory text, gazettes, and
> regulatory agency guidance—eliminating misquoted agency blogs and fear-mongering
> social media reposts.

---

## 1. CLI Invocation

```bash
.venv/bin/python -m scripts.verify_sources candidates.json \
  --preset regulatory_compliance \
  --min-primary 1 \
  --format both
```

*(Note: For regulatory compliance, **at least one Tier-1 official government /
regulatory source is mandatory**. A claim backed only by Tier 3/4 blogs or
consultancy advertorials MUST be marked "Unverified / Insufficient Upstream
Evidence" even if 10 blogs repeat the exact same rule.)*

---

## 2. Target Tier-1 Official Portals by Domain

| Domain / Region | Authoritative Tier-1 Portals | Typical Primary Documents |
| :--- | :--- | :--- |
| **Japan Medical & Trade** | `pmda.go.jp` (PMDA)<br>`mhlw.go.jp` (Ministry of Health, Labour and Welfare)<br>`meti.go.jp` (METI)<br>`customs.go.jp` (Japan Customs)<br>`nta.go.jp` (National Tax Agency)<br>`jetro.go.jp` (JETRO)<br>`e-gov.go.jp` (e-Gov Law Search) | PMDA review outlines, QMS inspection notices, DMAH/MAH requirements, Consumption Tax Invoice System (インボイス制度) rules, HS tariff schedules |
| **United States FDA / Trade / Tariff** | `fda.gov` (510(k), De Novo, PMA, UDI, Establishment Reg)<br>`ustr.gov` (Section 301 tariffs & exclusions)<br>`usitc.gov` (HTS tariff schedules)<br>`cbp.gov` (Customs & Border Protection rulings)<br>`federalregister.gov` / `ecfr.gov`<br>`bis.gov` (EAR export controls) | Federal Register final rules, CFR citations (21 CFR 807/820), FDA Guidance PDFs, USTR 4-year review schedules, CBP Section 321 / de minimis rules |
| **European Union** | `eur-lex.europa.eu` (Official Journal — EU MDR 2017/745, IVDR 2017/746, AI Act, GDPR, CBAM)<br>`ec.europa.eu` (MDCG guidance documents)<br>`ema.europa.eu`<br>`echa.europa.eu` (REACH / RoHS)<br>`edpb.europa.eu` | Regulation articles, transitional deadline amendments (e.g. Regulation (EU) 2023/607), official MDCG guidance PDFs |
| **China Regulatory & Customs** | `nmpa.gov.cn` (NMPA medical devices/drugs)<br>`customs.gov.cn` (GACC)<br>`mofcom.gov.cn` (MOFCOM)<br>`samr.gov.cn` (SAMR)<br>`chinatax.gov.cn` | Official announcements (公告), technical review guidelines, import/export control catalogs |

---

## 3. Targeted Upstream Hop Search Templates

- **PMDA / MHLW (JA/EN)**: `(site:pmda.go.jp OR site:mhlw.go.jp) "<topic / 通知 / QMS / DMAH>"`
- **Japan Tax / Customs (JA)**: `(site:nta.go.jp OR site:customs.go.jp) "<インボイス OR 関税 OR 消費税>"`
- **FDA 510(k) / Guidance**: `site:fda.gov "<device class / 510(k) / eSTAR / QMSR>"`
- **US Tariffs (Section 301 / HTS)**: `(site:ustr.gov OR site:federalregister.gov OR site:cbp.gov) "<Section 301 OR tariff rate OR HS code>"`
- **EU MDR / CBAM / AI Act**: `(site:eur-lex.europa.eu OR site:ec.europa.eu) "<2017/745 OR MDCG OR transitional>"`

---

## 4. Common Compliance Misinformation Traps

1. **Outdated Deadlines & Transition Extensions (Staleness Check)**: Blogs—and even older Tier-1 pages—frequently quote expired deadlines (e.g., original EU MDR 2024 cutoff instead of the amended Regulation (EU) 2023/607 extension to 2027/2028, or outdated US Section 301 rates). Whenever `verify_sources.py` flags `is_stale` (>18 months old), you MUST run a follow-up check on the official portal for superseding amendments and explicitly report the **effective date**.
2. **Consultancy Fear-Mongering & Lead-Gen Advertorials**: Chinese/English/Japanese registration agencies on Zhihu, WeChat, Baijiahao, and Medium routinely exaggerate penalties or invent "fast-track 30-day approvals" to sell consulting packages. Exclude them and verify official statutory timelines directly.
3. **Confusing Draft Proposals with Enacted Rules**: Distinguish Federal Register *Proposed Rules* / draft guidance from *Final Rules* with binding effective dates.
4. **Jurisdiction Conflation**: Never apply FDA 510(k) exemptions to PMDA Class II/III rules or EU MDR classifications—verify each jurisdiction's own statutory text.
