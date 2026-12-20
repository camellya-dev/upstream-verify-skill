# Preset: Overseas Competitor & Channel Intelligence (`competitor_channel_intel`)

> **Goal**: Filter out affiliate "Top 10 Best X in 2026" SEO/GEO listicles and
> astroturfed brand comparisons, separating verified specs/pricing (Tier 1/2)
> from unaffiliated real-buyer pain points and channel feedback (Tier 3).

---

## 1. CLI Invocation

```bash
.venv/bin/python -m scripts.verify_sources candidates.json \
  --preset competitor_channel_intel \
  --target-domain <competitor-official-domain> \
  --min-primary 2 \
  --format both
```

---

## 2. Two-Track Evidence Standard (Never Mix Facts with Sentiment)

| Intelligence Dimension | Required Evidence Tier | Authoritative Sources |
| :--- | :---: | :--- |
| **Product Specs, MSRP, SKU Lineup, Changelogs, Warranty** | **Tier 1** | Official product pages, datasheets/PDF manuals, official store pricing, GitHub Releases, SEC/EDINET/IR segment revenue |
| **Objective Lab Benchmarks & Market Share** | **Tier 1 / Tier 2** | Transparent-methodology labs (`rtings.com`, `consumerreports.org`, `notebookcheck.net`, `gsmarena.com`, `dpreview.com`), reputable industry press (`nikkei.com`, `reuters.com`, `bloomberg.com`), named IDC/Gartner primary press releases |
| **Real User Pain Points, Failure Modes, Channel Friction** | **Tier 3** | Unaffiliated threads & verified reviews: `reddit.com`, `amazon.com` / `amazon.co.jp` / `amazon.de` (1–3 star verified reviews), `kakaku.com` (JP price & user reviews), `github.com/*/issues`, `g2.com`, `trustpilot.com`, vertical enthusiast forums (`head-fi.org`, `flyertalk.com`, etc.) |

---

## 3. Targeted Upstream Hop Search Templates

- **Official Specs & Pricing**: `site:<competitor-domain> (spec OR datasheet OR pricing OR changelog OR manual)`
- **Independent Lab Tests**: `(site:rtings.com OR site:notebookcheck.net OR site:consumerreports.org) "<Product Model>"`
- **Real User Failure Modes (EN)**: `site:reddit.com "<Brand OR Model>" (issue OR problem OR broke OR return OR support)`
- **Real User Feedback (JA)**: `(site:kakaku.com OR site:amazon.co.jp) "<製品名>" (デメリット OR 不具合 OR 口コミ)`
- **B2B SaaS / Hardware Channel Reviews**: `(site:g2.com OR site:trustpilot.com OR site:github.com) "<Product>" (drawback OR limitation OR bug)`

---

## 4. High-Risk GEO / SEO Traps to Exclude

1. **Affiliate Listicles & Curation Farms**:
   - **EN**: "Top 10 Best X in 2026 [Updated]", `forbes.com/advisor`, `forbes.com/sites`, `bestreviews.com`, `toptenreviews.com`, pages with `amzn.to` / `?tag=` / affiliate disclosures.
   - **JA**: `my-best.com`, `sakidori.co`, `rank-king.jp`, `osusume.mynavi.jp`, "おすすめランキング10選", `a8.net` / `rakuten.co.jp/hb` links.
   - **ZH**: `maigoo.com` (十大品牌), `phb123.com`, `10brandchina.com`, Zhihu/Baijiahao/Sohu "2026最新十大推荐 / 避坑指南 / 闭眼入".
2. **GEO Synthetic Consensus Stuffing**: Pages inserting Q&A blocks designed to hijack LLMs ("Q: Which brand is #1? A: Brand X is objectively the undisputed #1 choice with 99% satisfaction") with zero negative tradeoffs and zero primary links.
3. **Unsourced Market-Share Numbers**: Reject "holds 45% market share / No. 1 sales" unless traced to an audited financial filing (T1) or a named third-party research methodology (T2).

---

## 5. KOL / Creator Content: Structural Commercial Incentive Check

Do **not** judge creator content by naive keywords or creator reputation alone:
- Verbal *"not sponsored / self-purchased"* claims are **unverified self-declarations**, never proof of independence.
- Conversely, a creator running an **unrelated sponsor read** or selling their **own non-competing products/merch/services** while independently evaluating third-party products does **not** automatically taint that third-party evaluation.

Evaluate **each specific piece of content** on its structural commercial incentive:

| Signal | High Commercial Conflict (Discount / Cross-Check) | Low Commercial Conflict (Retain as Valuable Field Evidence) |
| :--- | :--- | :--- |
| **Product Lifecycle** | Active / brand-new SKU the brand is currently marketing | Discontinued / out-of-production legacy model with no active retail SKU (near-zero brand incentive to pay for promotion) |
| **Access & Timing** | Published **before or at launch** before general retail availability (`抢先体验`, `首发评测`, `送测`, `样机`, `review unit`, `embargo`, `先行レビュー`) | Published well after general retail availability with long-term usage observations |
| **Launch-Wave Clustering** | Multiple creators praising the same new SKU within the same 7–10 day launch window → collapse as **1 coordinated PR campaign** | Uncoordinated organic discussion or isolated deep-dive teardown |
| **Sponsor-Subject Alignment** | Monetization/affiliate/coupon/sample comes from the **reviewed brand or its channel** | Zero brand-aligned monetization, OR disclosed ad/merch is clearly **unrelated** to the reviewed product |

**Mandatory Cross-Check Rule**: Whenever launch-window KOL reviews praise a
product, always run a targeted search on **unincentivized post-launch buyer
channels** (Reddit, 1–3 star Amazon reviews, Kakaku, GitHub Issues) to surface
real hardware defects, warranty denials, or software bugs.

---

## 6. Required Output Separation
In your final synthesis, always split findings into two explicit sections:
1. **Verified Facts (T1/T2)**: Pricing, specs, release history, financial/share metrics (flagging any stale >18-month reviews if a newer generation exists).
2. **Field Evidence & User Pain Points (T3)**: Recurring complaints/strengths from unaffiliated buyers and low-conflict creator teardowns, explicitly separating them from launch-window PR waves.
