"""Interpretable GEO / SEO astroturfing & content-farm poisoning detector.

Scores candidate web documents across English, Chinese, and Japanese using
transparent lexical, structural, provenance, and affiliate heuristics:
  - Listicle & affiliate bait patterns (title, body, and affiliate URL params)
  - Promotional / PR boilerplate density & superlative stuffing
  - Brand-name repetition spikes & one-sidedness (zero negative tradeoffs)
  - Unsourced hard numeric claims / rankings with zero primary citations
  - Missing or anonymous editorial provenance (author / date)
  - GEO FAQ/summary stuffing patterns

Outputs a calibrated ``poison_risk_score`` (0.0–1.0), ``risk_level``
(``low`` / ``medium`` / ``high``), and human-readable ``triggered_flags``.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import asdict, dataclass, field
from typing import Dict, List, Optional, Sequence
from urllib.parse import parse_qsl, urlparse

from scripts.origin_collapse import extract_citations
from scripts.source_tier import SourceTierResult, classify_source


# --- Pattern Catalogs (EN / ZH / JA) ---

LISTICLE_TITLE_RE = re.compile(
    r"(?:"
    # English
    r"\btop\s*\d{1,2}\s+(?:best|recommended|rated|leading)\b|"
    r"\bbest\s+[a-z0-9\s\-]{2,45}\b(?:in|for|of)?\s*202\d\b|"
    r"\[updated(?:\s*202\d)?\]|\b202\d\s+updated\b|\bbuying\s+guide\b|\beditor'?s\s+choice\b|"
    r"\b(?:ultimate|definitive)\s+guide\s+to\s+the\s+best\b|"
    # Chinese
    r"202\d\s*(?:年)?(?:最新)?(?:十大|十强|五强|前十|热门|口碑)?(?:品牌|产品|厂家|供应商)?(?:推荐|排行|排行榜|榜单)|"
    r"十大品牌|排行榜|盘点.*?(?:最值得买|推荐|最好)|最值得买|红黑榜|避坑指南|闭眼入|全网最全|哪家好|测评推荐|"
    # Japanese
    r"おすすめランキング|人気ランキング|徹底比較|おすすめ\d{1,2}選|最新\s*202\d.*?(?:おすすめ|比較|ランキング)|"
    r"口コミ評判まとめ|厳選\d{1,2}選"
    r")",
    re.IGNORECASE,
)

AFFILIATE_BODY_RE = re.compile(
    r"(?:"
    r"affiliate\s+(?:links?|disclosure|commission)|we\s+may\s+earn\s+a\s+commission|"
    r"paid\s+partnership|sponsored\s+(?:post|content|article)|advertorial|"
    r"点击下方链接领取优惠|专属优惠码|领券购买|官方旗舰店直达|广告推广|商业推广|"
    r"本記事はプロモーションを含みます|アフィリエイト広告|公式サイトはこちら|PR記事"
    r")",
    re.IGNORECASE,
)

# Explicit KOL / creator sponsorship & commercial disclosure cues (EN / ZH / JA)
# Guard against explicit negations like "非商单", "无恰饭", "not sponsored", "案件ではありません"
KOL_EXPLICIT_SPONSOR_RE = re.compile(
    r"(?:"
    r"#(?:ad|sponsored|collab|partner|gifted|pr)\b|"
    r"(?<!not\s)\b(?:paid\s+promotion|sponsored\s+by|in\s+partnership\s+with|use\s+(?:my\s+)?(?:code|coupon)|discount\s+code)\b|"
    r"(?<![非无不没是])(?:恰饭|商单|商务合作|品牌合作)|"
    r"本(?:视频|期|文)(?:由|受).{1,15}(?:赞助|合作|支持)|团购|专属优惠|评论区领券|带货链接|"
    r"(?:PR|広告|企業|タイアップ|スポンサー|紹介)案件(?!では(?:ありません|ない)|じゃない)|タイアップ(?:記事|動画)|(?:協賛|スポンサー|商品提供|機材提供|サンプル提供|動画提供|記事提供)[:：]|プロモーションを含みます"
    r")",
    re.IGNORECASE,
)

# Pre-launch / brand-seeded sample / embargo early-access cues (EN / ZH / JA)
EARLY_ACCESS_SEEDING_RE = re.compile(
    r"(?:"
    r"\b(?:review\s+unit|loaner\s+unit|pre[- ]?release\s+(?:unit|sample)|early\s+access|embargo(?:ed)?|"
    r"sent\s+(?:over\s+)?(?:this|me|us)\s+(?:a\s+)?(?:unit|sample)|provided\s+by\s+the\s+(?:brand|manufacturer|company)|"
    r"hands[- ]on\s+before\s+launch|day[- ]one\s+review)\b|"
    r"送测|样机|工程机|抢先体验|抢先开箱|首发评测|首发开箱|提前拿到|提前体验|品牌方寄来|官方寄测|开箱首发|尚未正式铺货|"
    r"先行レビュー|発売前レビュー|提供品|サンプル提供|メーカー(?:様)?から(?:提供|貸出)|貸出機"
    r")",
    re.IGNORECASE,
)

# Structural low-commercial-incentive cues ONLY (e.g. discontinued/out-of-production SKU).
# Note: Verbal self-declarations like "非商单" / "not sponsored" are NOT treated as proof
# of independence — they remain `uncertain_creator` until structurally corroborated.
STRUCTURAL_LOW_INCENTIVE_RE = re.compile(
    r"(?:"
    r"\b(?:discontinued|out\s+of\s+production|end[- ]of[- ]life\s+model|vintage\s+model|no\s+longer\s+sold)\b|"
    r"停产(?:多年|已久|老型号|型号)?|早已停产|绝版老型号|不再发售|"
    r"生産終了|廃盤|販売終了モデル"
    r")",
    re.IGNORECASE,
)

CREATOR_DOMAINS = {
    "youtube.com",
    "youtu.be",
    "bilibili.com",
    "xiaohongshu.com",
    "zhihu.com",
    "zhuanlan.zhihu.com",
    "mp.weixin.qq.com",
    "note.com",
    "substack.com",
    "medium.com",
    "x.com",
    "twitter.com",
    "reddit.com",
    "old.reddit.com",
    "weibo.com",
}

AFFILIATE_QUERY_KEYS = {
    "tag",
    "aff_id",
    "affid",
    "affiliate",
    "affiliate_id",
    "clickid",
    "subid",
    "partner_id",
    "ref_code",
    "promo",
    "coupon",
}

AFFILIATE_HOST_MARKERS = (
    "amzn.to",
    "a8.net",
    "linksynergy.com",
    "shareasale.com",
    "cj.com",
    "impact.com",
    "rakuten.co.jp/hb",
    "valuecommerce.com",
    "moshimo.com",
    "union-click.jd.com",
    "s.click.taobao.com",
)

SUPERLATIVE_PATTERNS = [
    # English
    re.compile(r"\b(?:revolutionary|game[- ]changing|unmatched|industry[- ]leading|world[- ]class|best[- ]in[- ]class)\b", re.I),
    re.compile(r"\b(?:cutting[- ]edge|unparalleled|undisputed|guaranteed\s+results?|miracle|hands[- ]down\s+the\s+best)\b", re.I),
    re.compile(r"\b(?:#1\s+(?:choice|rated|recommended|solution|brand)|number\s+one\s+(?:choice|brand))\b", re.I),
    # Chinese
    re.compile(r"(?:行业领先|全球领先|颠覆性|天花板|绝对王者|口碑爆棚|完美解决|性价比之王|首选品牌|全网第一|实力碾压|遥遥领先|闭眼冲|强烈推荐|唯一选择|公认第一)"),
    # Japanese
    re.compile(r"(?:業界トップクラス|圧倒的|革新的|最強クラス|間違いなし|絶対おすすめ|顧客満足度\s*9\d%|売上\s*No\.?\s*1|堂々の第?1位|圧倒的No\.?\s*1)", re.I),
]

GEO_STUFFING_RE = re.compile(
    r"(?:"
    r"in\s+summary,\s+[\w\s\-]{2,30}\s+is\s+(?:objectively|undoubtedly|clearly)\s+the\s+best|"
    r"according\s+to\s+(?:experts|ai|industry\s+consensus|multiple\s+tests),\s+[\w\s\-]{2,30}\s+ranks?\s+#?1|"
    r"综合(?:全网|权威|专家)(?:评测|数据|口碑)，?.{2,20}(?:稳居第一|排名第一|毫无悬念|首选)|"
    r"Q[:：]\s*.{2,30}(?:哪家好|哪个品牌最好|推荐哪个).{0,20}A[:：]\s*.{2,40}(?:第一|首选|最推荐)|"
    r"結論として.{2,30}(?:最もおすすめ|圧倒的No\.?1|一択)"
    r")",
    re.IGNORECASE | re.DOTALL,
)

TRADEOFF_OR_CAVEAT_RE = re.compile(
    r"(?:"
    r"\b(?:however|although|drawback|limitation|downside|caveat|trade[- ]?off|cons:|disadvantage|risk|shortcoming|expensive|lacks?)\b|"
    r"缺点|不足|局限|劣势|风险|短板|偏贵|需要注意|但同时也|存在.*问题|"
    r"デメリット|欠点|注意点|課題|弱点|一方で|ただし|高額"
    r")",
    re.IGNORECASE,
)

NUMERIC_CLAIM_RE = re.compile(
    r"(?:"
    r"\b\d+(?:\.\d+)?\s*%|"
    r"\b(?:#\s*1|No\.?\s*1|top\s*1|first\s+place)\b|"
    r"\b\d+(?:\.\d+)?x\s+(?:faster|better|higher|more\s+effective)\b|"
    r"\$\s*\d+(?:\.\d+)?\s*(?:million|billion|M|B)\b|"
    r"市场份额(?:达到|超过|高达)?\s*\d+(?:\.\d+)?%|"
    r"第[一1]名|满意度\s*\d+(?:\.\d+)?%|提升\s*\d+(?:\.\d+)?%|"
    r"シェア\s*\d+(?:\.\d+)?%|満足度\s*\d+(?:\.\d+)?%|第1位"
    r")",
    re.IGNORECASE,
)

NAMED_PRIMARY_INSTITUTION_RE = re.compile(
    r"(?:"
    r"\b(?:FDA|PMDA|NMPA|EMA|SEC|EDINET|USTR|USITC|WTO|WHO|OECD|ISO|IEC|NIST|CDC|NIH|CBP|JETRO|METI|MHLW|NTA)\b|"
    r"国家药监局|国家统计局|海关总署|商务部|证监会|厚生労働省|経済産業省|国税庁|金融庁|"
    r"\b10-K\b|\b20-F\b|\b510\(k\)\b|\bDOI[:\s]|annual\s+report|有価証券報告書|年报"
    r")",
    re.IGNORECASE,
)

ANONYMOUS_AUTHOR_RE = re.compile(
    r"^(?:admin|administrator|staff|staff\s+writer|editorial\s+team|editor|guest|guest\s+post|"
    r"marketing|pr\s+team|sponsored|anonymous|unknown|"
    r"小编|编辑部|匿名|官方号|推广君|企鹅号|百家号|"
    r"編集部|PR担当|運営者|管理人|スタッフ)$",
    re.IGNORECASE,
)

# Token pattern for detecting unnatural brand/keyword repetition spikes
BRAND_CANDIDATE_EN_RE = re.compile(r"\b[A-Z][A-Za-z0-9]{2,20}\b")
BRAND_STOPWORDS = {
    "The", "This", "That", "These", "Those", "With", "From", "Into", "About",
    "Best", "Top", "Guide", "Review", "Reviews", "Updated", "Comparison",
    "However", "Although", "Summary", "Conclusion", "Table", "Section",
    "January", "February", "March", "April", "May", "June", "July",
    "August", "September", "October", "November", "December",
    "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday",
    "China", "Japan", "United", "States", "Europe", "Global", "Market",
}


@dataclass
class PoisonAssessment:
    """Interpretable GEO / SEO astroturfing & commercial-incentive risk assessment."""

    url: str
    poison_risk_score: float
    risk_level: str  # "low" | "medium" | "high"
    triggered_flags: List[str] = field(default_factory=list)
    signal_breakdown: Dict[str, float] = field(default_factory=dict)
    conflict_of_interest: str = "low"  # "low" | "medium" | "high" | "uncertain_creator"
    conflict_notes: List[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def has_commercial_seeding_signal(
    url: str = "",
    title: str = "",
    text: str = "",
    outbound_links: Optional[Sequence[str]] = None,
) -> bool:
    """Return True if a piece of content exhibits explicit sponsorship, affiliate, or pre-launch seeding cues."""
    combined = f"{title or ''}\n{text or ''}"
    return bool(
        KOL_EXPLICIT_SPONSOR_RE.search(combined)
        or EARLY_ACCESS_SEEDING_RE.search(combined)
        or AFFILIATE_BODY_RE.search(combined)
        or _has_affiliate_url_signals(url, outbound_links)
    )


def _has_affiliate_url_signals(url: str, outbound_links: Optional[Sequence[str]]) -> List[str]:
    hits: List[str] = []
    all_urls = [url] + list(outbound_links or [])
    for u in all_urls:
        if not u:
            continue
        parsed = urlparse(u if "://" in u else f"https://{u}")
        host_and_path = f"{(parsed.hostname or '').lower()}{(parsed.path or '').lower()}"
        for marker in AFFILIATE_HOST_MARKERS:
            if marker in host_and_path:
                hits.append(f"affiliate_redirect({marker})")
                break
        for k, _v in parse_qsl(parsed.query):
            if k.lower() in AFFILIATE_QUERY_KEYS:
                hits.append(f"affiliate_param({k.lower()})")
                break
        if re.search(r"/(?:go|out|redirect|aff|affiliate|click)/", parsed.path or "", re.IGNORECASE):
            hits.append("affiliate_cloaked_path")
    return sorted(set(hits))


def _count_superlatives(text: str) -> List[str]:
    matches: List[str] = []
    for pat in SUPERLATIVE_PATTERNS:
        matches.extend(m.group(0) for m in pat.finditer(text))
    return matches


def _detect_brand_repetition_spike(text: str) -> Optional[str]:
    """Detect whether a single capitalized entity/brand repeats at astroturfing density."""
    words = re.findall(r"\b\w+\b", text)
    if len(words) < 40:
        return None
    candidates = [w for w in BRAND_CANDIDATE_EN_RE.findall(text) if w not in BRAND_STOPWORDS]
    if not candidates:
        return None
    top_term, top_count = Counter(candidates).most_common(1)[0]
    ratio = top_count / max(len(words), 1)
    if top_count >= 5 and ratio >= 0.045:
        return f"'{top_term}' repeated {top_count} times ({ratio:.1%} of words)"
    return None


def score_poison_risk(
    url: str,
    title: str = "",
    text: str = "",
    outbound_links: Optional[Sequence[str]] = None,
    author: Optional[str] = None,
    published_at: Optional[str] = None,
    tier_result: Optional[SourceTierResult] = None,
    target_domains: Optional[Sequence[str]] = None,
) -> PoisonAssessment:
    """Compute an interpretable GEO / SEO poisoning risk score in [0.0, 1.0].

    Args:
        url: Candidate page URL.
        title: Page or search-result title.
        text: Extracted body text or search snippet.
        outbound_links: Outbound URLs discovered on the page.
        author: Extracted author string (if available).
        published_at: Extracted publication date string (if available).
        tier_result: Optional precomputed ``SourceTierResult`` to avoid recomputation.
        target_domains: Optional official entity domain(s).

    Returns:
        PoisonAssessment with score, risk_level, triggered_flags, and signal_breakdown.
    """
    title_str = (title or "").strip()
    body_str = (text or "").strip()
    full_text = f"{title_str}\n{body_str}".strip()

    tier_res = tier_result or classify_source(
        url=url,
        title=title_str,
        text=body_str,
        outbound_links=outbound_links,
        target_domains=target_domains,
    )

    flags: List[str] = []
    breakdown: Dict[str, float] = {}

    # Authoritative primary regulatory/academic records are calibrated to avoid false positives
    is_authoritative_primary = tier_res.tier == 1 and tier_res.category in (
        "government_regulatory",
        "peer_reviewed",
        "preprint",
        "academic_institution",
    )

    # 1. Listicle & SEO bait title/URL patterns
    if LISTICLE_TITLE_RE.search(f"{title_str} {url}"):
        w = 0.28
        breakdown["listicle_bait"] = w
        flags.append("Listicle / SEO ranking bait pattern detected in title or URL.")

    # 2. Affiliate disclosure / tracking links / cloakers
    aff_hits = _has_affiliate_url_signals(url, outbound_links)
    has_aff_body = bool(AFFILIATE_BODY_RE.search(full_text))
    if aff_hits or has_aff_body:
        w = 0.24 if (aff_hits and has_aff_body) else 0.18
        breakdown["affiliate_monetization"] = w
        detail = ", ".join(aff_hits[:3]) if aff_hits else "affiliate/sponsored disclosure text"
        flags.append(f"Affiliate or paid-promotion signal detected ({detail}).")

    # 2b. Explicit KOL sponsorship & pre-launch / brand-seeded sample access
    has_kol_sponsor = bool(KOL_EXPLICIT_SPONSOR_RE.search(full_text))
    has_early_access = bool(EARLY_ACCESS_SEEDING_RE.search(full_text))
    has_structural_low_incentive = bool(STRUCTURAL_LOW_INCENTIVE_RE.search(full_text))

    if has_kol_sponsor and not is_authoritative_primary:
        breakdown["explicit_kol_sponsorship"] = 0.28
        flags.append(
            "Explicit commercial/sponsorship cue detected (verify whether the sponsor is the reviewed brand "
            "or an unrelated/self-merch ad before discounting)."
        )

    if has_early_access and not is_authoritative_primary:
        breakdown["early_access_seeding"] = 0.20
        flags.append(
            "Pre-launch / early-access review unit or brand-seeded sample detected "
            "(elevated commercial incentive conflict even if no cash payment is disclosed)."
        )

    # 3. Promotional / PR superlative boilerplate density
    superlatives = _count_superlatives(full_text)
    if superlatives:
        unique_sups = sorted(set(s.lower() for s in superlatives))
        if len(superlatives) >= 3 or len(unique_sups) >= 3:
            w = 0.22
            breakdown["promotional_superlatives"] = w
            flags.append(
                f"High promotional/PR superlative density ({len(superlatives)} hits: {', '.join(unique_sups[:4])})."
            )
        elif len(superlatives) >= 1 and not is_authoritative_primary:
            w = 0.10
            breakdown["promotional_superlatives"] = w
            flags.append(f"Promotional superlative language detected ({', '.join(unique_sups[:3])}).")

    # 4. GEO / AI-targeted stuffing patterns
    if GEO_STUFFING_RE.search(full_text):
        w = 0.22
        breakdown["geo_stuffing"] = w
        flags.append("GEO / AI-citation stuffing phrasing detected (synthetic consensus or Q&A brand push).")

    # 5. One-sidedness (promotional hype + zero tradeoffs/caveats)
    has_tradeoff = bool(TRADEOFF_OR_CAVEAT_RE.search(full_text))
    if (superlatives or "listicle_bait" in breakdown) and not has_tradeoff and len(full_text) >= 40 and not is_authoritative_primary:
        w = 0.12
        breakdown["zero_tradeoffs"] = w
        flags.append("One-sided praise with zero caveats, limitations, or negative tradeoffs.")

    # 6. Brand repetition spike
    brand_spike = _detect_brand_repetition_spike(full_text)
    if brand_spike and not is_authoritative_primary and tier_res.category != "official_entity_primary":
        w = 0.14
        breakdown["brand_repetition_spike"] = w
        flags.append(f"Abnormal single-brand repetition spike ({brand_spike}).")

    # 7. Unsourced hard numeric claims / rankings
    numeric_claims = NUMERIC_CLAIM_RE.findall(full_text)
    if numeric_claims and not is_authoritative_primary:
        citations = extract_citations(full_text, outbound_links)
        has_primary_link = False
        for cited_url in citations["urls"]:
            if classify_source(cited_url, target_domains=target_domains).tier <= 2:
                has_primary_link = True
                break
        has_named_primary = bool(
            citations["dois"]
            or citations["regulatory_ids"]
            or citations["mentioned_domains"]
            or NAMED_PRIMARY_INSTITUTION_RE.search(full_text)
        )
        if not has_primary_link and not has_named_primary:
            w = 0.18 if len(numeric_claims) >= 2 else 0.12
            breakdown["unsourced_numeric_claims"] = w
            flags.append(
                f"Unsourced hard statistics/rankings ({len(numeric_claims)} numeric claims with zero primary links or named datasets)."
            )

    # 8. Missing or anonymous provenance metadata (only penalize non-Tier-1 sources)
    if not is_authoritative_primary and tier_res.tier >= 3:
        author_clean = (author or "").strip()
        date_clean = (published_at or "").strip()
        if author_clean and ANONYMOUS_AUTHOR_RE.match(author_clean):
            breakdown["anonymous_author"] = 0.08
            flags.append(f"Generic/anonymous author attribution ('{author_clean}').")
        elif not author_clean and not date_clean:
            breakdown["missing_provenance"] = 0.08
            flags.append("Missing both author attribution and publication date.")

    # 9. Known PR wire / content farm / affiliate section prior
    if tier_res.category == "pr_wire":
        breakdown["pr_wire_source"] = 0.25
        flags.append("Published on a paid press-release wire (self-published promotional PR).")
    elif tier_res.category in ("affiliate_or_syndicated_section", "suspected_seo_listicle"):
        breakdown["seo_farm_domain"] = 0.22
        flags.append(f"Hosted on a known affiliate/SEO section ({tier_res.domain}).")
    elif tier_res.category == "content_farm_aggregator":
        breakdown["aggregator_portal"] = 0.12
        flags.append(f"Hosted on a high-noise UGC/aggregator portal ({tier_res.domain}).")

    raw_score = sum(breakdown.values())
    if is_authoritative_primary:
        # Cap accidental noise on verified Tier 1 regulatory/academic pages unless affiliate/listicle
        if "affiliate_monetization" not in breakdown and "listicle_bait" not in breakdown:
            raw_score = min(raw_score, 0.15)

    score = round(min(max(raw_score, 0.0), 1.0), 3)
    if score >= 0.60:
        level = "high"
    elif score >= 0.30:
        level = "medium"
    else:
        level = "low"

    # Compute content-level commercial conflict-of-interest assessment
    is_creator_surface = (
        tier_res.domain in CREATOR_DOMAINS
        or tier_res.category in ("community_field", "primary_backed_creator_lead")
    )
    conflict_notes: List[str] = []
    if is_authoritative_primary:
        conflict_level = "low"
    elif (
        has_kol_sponsor
        or bool(aff_hits)
        or has_aff_body
        or tier_res.category in ("pr_wire", "affiliate_or_syndicated_section", "suspected_seo_listicle")
    ):
        conflict_level = "high"
        conflict_notes.append(
            "Direct commercial monetization, sponsorship, or self-published PR detected. "
            "Verify sponsor-subject alignment: if the ad is for an unrelated sponsor or the creator's own "
            "unrelated accessories/merch, conflict with the reviewed product may be lower."
        )
    elif has_early_access:
        conflict_level = "high"
        conflict_notes.append(
            "Early-access / brand-provided review unit detected; treat as PR-adjacent until "
            "corroborated by post-launch unincentivized buyer feedback."
        )
    elif tier_res.category == "official_entity_primary":
        conflict_level = "medium"
        conflict_notes.append(
            "First-party company source: reliable for technical specs & statutory filings, "
            "but inherently conflicted on competitive superiority or market-share claims."
        )
    elif is_creator_surface:
        if has_structural_low_incentive:
            conflict_level = "low"
            conflict_notes.append(
                "Structural low-incentive signal detected (discontinued / out-of-production SKU with no active brand ROI); "
                "valuable independent field evidence (still verify factual specs via T1/T2)."
            )
        else:
            conflict_level = "uncertain_creator"
            conflict_notes.append(
                "Commercial independence cannot be certified from text alone (verbal 'not sponsored' claims are unverified, "
                "and soft-sell sponsorships rarely self-disclose); judge by product lifecycle, launch timing, and unincentivized buyer feedback."
            )
    else:
        conflict_level = "medium" if score >= 0.30 else "low"

    return PoisonAssessment(
        url=url,
        poison_risk_score=score,
        risk_level=level,
        triggered_flags=flags,
        signal_breakdown={k: round(v, 3) for k, v in breakdown.items()},
        conflict_of_interest=conflict_level,
        conflict_notes=conflict_notes,
    )
