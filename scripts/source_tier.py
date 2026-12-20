"""Tier 1-4 authority taxonomy classifier for web sources.

Evaluates candidate URLs (with optional title, body snippet, and target entity
domains) into an explicit 4-tier provenance hierarchy:
  - Tier 1: Primary / Authoritative Upstream (gov/regulators, statutory filings,
            peer-reviewed research, official docs/IR/changelogs)
  - Tier 2: Reputable Secondary / Industry Standards (major financial press,
            recognized industry research, structured corporate registries)
  - Tier 3: First-Hand Community / Field Evidence (unaffiliated user forums,
            GitHub issues, verified buyer reviews — good for pain points, not
            authoritative for statutory/financial facts)
  - Tier 4: Low-Trust / Secondary Aggregators / Content Farms / PR Wires
            (syndicated rewrites, SEO affiliate listicles, paid PR wires,
            unsourced UGC repost portals, unknown unverified domains)
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Iterable, List, Optional, Sequence
from urllib.parse import parse_qs, unquote, urlparse


TIER_LABELS = {
    1: "Tier 1: Primary / Authoritative Upstream",
    2: "Tier 2: Reputable Secondary / Industry Standards",
    3: "Tier 3: First-Hand Community / Field Evidence",
    4: "Tier 4: Low-Trust / Secondary Aggregator / Content Farm",
}

# --- Tier 1 Domain Suffixes & Explicit Registries ---

GOV_TLD_SUFFIXES = (
    ".gov",
    ".gov.uk",
    ".gov.cn",
    ".gov.au",
    ".gov.sg",
    ".gov.hk",
    ".gov.tw",
    ".gov.ca",
    ".gov.in",
    ".gov.de",
    ".gouv.fr",
    ".gob.es",
    ".gob.mx",
    ".go.jp",
    ".lg.jp",
    ".go.kr",
    ".mil",
    ".europa.eu",
)

# Japanese prefectural government domains use both .lg.jp and pref.<name>.jp
JAPAN_PREFECTURE_HOST_PATTERN = re.compile(
    r"^(?:[a-z0-9-]+\.)*pref\.[a-z-]+\.jp$",
    re.IGNORECASE,
)

ACADEMIC_TLD_SUFFIXES = (
    ".edu",
    ".ac.uk",
    ".ac.jp",
    ".edu.cn",
    ".edu.au",
    ".edu.sg",
    ".edu.hk",
    ".edu.tw",
)

TIER1_REGULATORY_AND_STATUTORY_DOMAINS = {
    # US federal & statutory
    "fda.gov",
    "sec.gov",
    "ustr.gov",
    "usitc.gov",
    "cbp.gov",
    "census.gov",
    "bls.gov",
    "ftc.gov",
    "doj.gov",
    "justice.gov",
    "treasury.gov",
    "commerce.gov",
    "trade.gov",
    "bis.gov",
    "irs.gov",
    "uspto.gov",
    "federalregister.gov",
    "congress.gov",
    "ecfr.gov",
    "nih.gov",
    "cdc.gov",
    "epa.gov",
    "fcc.gov",
    # Japan government, regulatory & statutory
    "pmda.go.jp",
    "mhlw.go.jp",
    "meti.go.jp",
    "nta.go.jp",
    "houjin-bangou.nta.go.jp",
    "customs.go.jp",
    "fsa.go.jp",
    "edinet-fsa.go.jp",
    "disclosure2.edinet-fsa.go.jp",
    "jetro.go.jp",
    "jpo.go.jp",
    "e-gov.go.jp",
    "stat.go.jp",
    "cao.go.jp",
    "mof.go.jp",
    "jpx.co.jp",
    "boj.or.jp",
    # China government, regulatory & statutory disclosure
    "nmpa.gov.cn",
    "samr.gov.cn",
    "customs.gov.cn",
    "mofcom.gov.cn",
    "stats.gov.cn",
    "gsxt.gov.cn",
    "chinatax.gov.cn",
    "miit.gov.cn",
    "pbc.gov.cn",
    "csrc.gov.cn",
    "cninfo.com.cn",
    "sse.com.cn",
    "szse.cn",
    "hkexnews.hk",
    # EU / UK / International bodies & standards
    "europa.eu",
    "ema.europa.eu",
    "ec.europa.eu",
    "eur-lex.europa.eu",
    "echa.europa.eu",
    "efsa.europa.eu",
    "edpb.europa.eu",
    "companieshouse.gov.uk",
    "find-and-update.company-information.service.gov.uk",
    "gov.uk",
    "who.int",
    "wto.org",
    "oecd.org",
    "worldbank.org",
    "imf.org",
    "un.org",
    "unctad.org",
    "wipo.int",
    "iso.org",
    "iec.ch",
    "ietf.org",
    "w3.org",
    "nist.gov",
    "clinicaltrials.gov",
}

TIER1_PEER_REVIEWED_DOMAINS = {
    "doi.org",
    "dx.doi.org",
    "pubmed.ncbi.nlm.nih.gov",
    "pmc.ncbi.nlm.nih.gov",
    "ncbi.nlm.nih.gov",
    "nature.com",
    "science.org",
    "thelancet.com",
    "nejm.org",
    "bmj.com",
    "jamanetwork.com",
    "ieee.org",
    "ieeexplore.ieee.org",
    "acm.org",
    "dl.acm.org",
    "sciencedirect.com",
    "springer.com",
    "link.springer.com",
    "wiley.com",
    "onlinelibrary.wiley.com",
    "plos.org",
    "journals.plos.org",
    "pnas.org",
    "cell.com",
    "oup.com",
    "academic.oup.com",
    "cambridge.org",
    "tandfonline.com",
    "frontiersin.org",
    "cochranelibrary.com",
    "jstage.jst.go.jp",
    "ci.nii.ac.jp",
}

TIER1_PREPRINT_DOMAINS = {
    "arxiv.org",
    "biorxiv.org",
    "medrxiv.org",
    "ssrn.com",
    "chemrxiv.org",
}

# --- Tier 2 Reputable Secondary / Industry Standards ---

TIER2_NEWS_AND_FINANCIAL_DOMAINS = {
    "reuters.com",
    "bloomberg.com",
    "nikkei.com",
    "asia.nikkei.com",
    "ft.com",
    "wsj.com",
    "economist.com",
    "apnews.com",
    "bbc.com",
    "bbc.co.uk",
    "nytimes.com",
    "washingtonpost.com",
    "theguardian.com",
    "cnbc.com",
    "caixin.com",
    "caixinglobal.com",
    "yicai.com",
    "nhk.or.jp",
    "asahi.com",
    "yomiuri.co.jp",
    "mainichi.jp",
    "kyodonews.net",
    "jiji.com",
    "toyokeizai.net",
    "diamond.jp",
    "itmedia.co.jp",
    "impress.co.jp",
    "theinformation.com",
    "techcrunch.com",
    "arstechnica.com",
    "wired.com",
    "theverge.com",
    "anandtech.com",
    "tomshardware.com",
    "scmp.com",
    "straitstimes.com",
    "handelsblatt.com",
    "lesechos.fr",
}

TIER2_RESEARCH_AND_REGISTRY_DOMAINS = {
    "gartner.com",
    "idc.com",
    "forrester.com",
    "mckinsey.com",
    "bcg.com",
    "bain.com",
    "deloitte.com",
    "pwc.com",
    "ey.com",
    "kpmg.com",
    "statista.com",
    "dnb.com",
    "opencorporates.com",
    "pitchbook.com",
    "crunchbase.com",
    "tianyancha.com",
    "qichacha.com",
    "qcc.com",
    "tdb.co.jp",
    "tsr-net.co.jp",
    "moodys.com",
    "spglobal.com",
    "fitchratings.com",
    "pewresearch.org",
    "brookings.edu",
    "csis.org",
    "rand.org",
    "rtings.com",
    "consumerreports.org",
    "notebookcheck.net",
    "gsmarena.com",
    "dpreview.com",
    "dxomark.com",
    "importyeti.com",
    "panjiva.com",
}

# --- Tier 3 First-Hand Community / Field Evidence ---

TIER3_COMMUNITY_DOMAINS = {
    "reddit.com",
    "old.reddit.com",
    "news.ycombinator.com",
    "github.com",
    "gitlab.com",
    "stackoverflow.com",
    "stackexchange.com",
    "superuser.com",
    "serverfault.com",
    "trustpilot.com",
    "g2.com",
    "capterra.com",
    "glassdoor.com",
    "amazon.com",
    "amazon.co.jp",
    "amazon.co.uk",
    "amazon.de",
    "amazon.fr",
    "kakaku.com",
    "review.rakuten.co.jp",
    "5ch.net",
    "detail.chiebukuro.yahoo.co.jp",
    "qiita.com",
    "zenn.dev",
    "dev.to",
    "v2ex.com",
    "xiaohongshu.com",
    "tieba.baidu.com",
    "head-fi.org",
    "flyertalk.com",
    "x.com",
    "twitter.com",
    "youtube.com",
    "youtu.be",
    "substack.com",
    "note.com",
    "wikipedia.org",
    "en.wikipedia.org",
    "zh.wikipedia.org",
    "ja.wikipedia.org",
    "linkedin.com",
}

# --- Tier 4 Press Release Wires, Content Farms & Aggregators ---

TIER4_PR_WIRE_DOMAINS = {
    "prnewswire.com",
    "businesswire.com",
    "globenewswire.com",
    "accesswire.com",
    "einpresswire.com",
    "prweb.com",
    "prtimes.jp",
    "atpress.ne.jp",
    "dreamnews.jp",
    "value-press.com",
    "newswire.com",
    "issuewire.com",
    "openpr.com",
    "abnewswire.com",
    "prlog.org",
    "24-7pressrelease.com",
    "meitongshe.com",
    "prnasia.com",
}

TIER4_CONTENT_FARM_AND_AGGREGATOR_DOMAINS = {
    # Chinese UGC repost / aggregator / listicle portals
    "baijiahao.baidu.com",
    "mbd.baidu.com",
    "jingyan.baidu.com",
    "zhidao.baidu.com",
    "wenku.baidu.com",
    "sohu.com",
    "dy.163.com",
    "toutiao.com",
    "mp.weixin.qq.com",
    "new.qq.com",
    "zhihu.com",
    "zhuanlan.zhihu.com",
    "blog.csdn.net",
    "csdn.net",
    "jianshu.com",
    "360doc.com",
    "docin.com",
    "k.sina.com.cn",
    "maigoo.com",
    "phb123.com",
    "10brandchina.com",
    "cnpp.cn",
    "smzdm.com",
    "chinaz.com",
    "zol.com.cn",
    "pconline.com.cn",
    # Japanese affiliate listicle / curation farms
    "my-best.com",
    "sakidori.co",
    "rank-king.jp",
    "osusume.mynavi.jp",
    "choi-full.com",
    "pic-s.jp",
    "customlife-media.jp",
    "rentio.jp",
    "ameblo.jp",
    "hatenablog.com",
    "fc2.com",
    # English syndicated aggregators / affiliate farms / unvetted UGC
    "msn.com",
    "flipboard.com",
    "aol.com",
    "quora.com",
    "bestreviews.com",
    "toptenreviews.com",
    "thespruce.com",
    "ezinearticles.com",
    "blogspot.com",
    "wordpress.com",
    "wixsite.com",
    "weebly.com",
    "slideshare.net",
    "scribd.com",
    "medium.com",
}

# Specific path overrides on otherwise reputable domains (e.g. contributor/affiliate sections)
TIER4_HOST_PATH_PATTERNS = (
    ("forbes.com", re.compile(r"^/(advisor|sites|vetted)/", re.IGNORECASE)),
    ("163.com", re.compile(r"^/dy/", re.IGNORECASE)),
    ("yahoo.com", re.compile(r"^/(lifestyle|shopping)/", re.IGNORECASE)),
    ("usatoday.com", re.compile(r"/(sponsor|reviewed)/", re.IGNORECASE)),
    ("cnn.com", re.compile(r"^/cnn-underscored/", re.IGNORECASE)),
    ("nymag.com", re.compile(r"^/strategist/", re.IGNORECASE)),
)

# Official documentation / IR subdomain & path patterns
OFFICIAL_SUBDOMAIN_PREFIXES = (
    "docs.",
    "doc.",
    "developer.",
    "developers.",
    "ir.",
    "investor.",
    "investors.",
    "support.",
    "help.",
    "legal.",
    "regulatory.",
    "compliance.",
    "standards.",
    "status.",
)

OFFICIAL_PATH_PATTERN = re.compile(
    r"/(investor[-_]?relations|investors?|ir|annual[-_]?report|10-k|20-f|filings?|"
    r"docs?|documentation|api[-_]?reference|changelog|release[-_]?notes|"
    r"releases|regulatory|compliance|official[-_]?notice|announcements?)(/|$)",
    re.IGNORECASE,
)

CORPORATE_MARKETING_PATH_PATTERN = re.compile(
    r"/(blog|blogs|marketing|why-us|why-[a-z0-9-]+|compare|comparison|vs-[a-z0-9-]+|"
    r"alternatives?|promo|campaign|case-stud(?:y|ies))(/|$)",
    re.IGNORECASE,
)

GITHUB_PRIMARY_PATH_PATTERN = re.compile(
    r"^/[^/]+/[^/]+/(releases|blob|tree|raw|wiki|security/advisories)(/|$)",
    re.IGNORECASE,
)

GITHUB_COMMUNITY_PATH_PATTERN = re.compile(
    r"^/[^/]+/[^/]+/(issues|discussions|pull)(/|$)",
    re.IGNORECASE,
)

# Common outbound redirect wrappers -> query parameter holding the true target URL
REDIRECT_WRAPPER_PARAMS = {
    "link.zhihu.com": ("target",),
    "link.juejin.cn": ("target",),
    "link.csdn.net": ("target",),
    "link.jianshu.com": ("t",),
    "google.com": ("q", "url"),
    "l.facebook.com": ("u",),
    "lm.facebook.com": ("u",),
    "out.reddit.com": ("url",),
    "t.umblr.com": ("z",),
    "steamcommunity.com": ("url", "u"),
    "safelinks.protection.outlook.com": ("url",),
}

# Creator / UGC platforms that can be promoted to Tier 3 ("primary_backed_creator_lead")
# ONLY when they cite verifiable Tier 1/2 primary links and have no SEO listicle cues.
CREATOR_PROMOTABLE_DOMAINS = {
    "zhihu.com",
    "zhuanlan.zhihu.com",
    "mp.weixin.qq.com",
    "medium.com",
    "jianshu.com",
    "hatenablog.com",
}

SEO_LISTICLE_URL_OR_TITLE_PATTERN = re.compile(
    r"(top[\s\-_]*\d+|best[\s\-_]+.{2,40}\b202\d\b|"
    r"十大品牌|十大推荐|排行榜|最值得买|红黑榜|避坑指南|测评推荐|盘点.*推荐|"
    r"おすすめランキング|人気ランキング|徹底比較|おすすめ\d+選|"
    r"/(sponsored|advertorial|affiliate|best-of|top-10)/)",
    re.IGNORECASE,
)


@dataclass
class SourceTierResult:
    """Structured Tier 1-4 authority evaluation for a single web source."""

    url: str
    domain: str
    tier: int
    tier_label: str
    authority_score: float
    category: str
    reasons: List[str] = field(default_factory=list)
    provenance_notes: List[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def unwrap_redirect_url(url: str, max_depth: int = 3) -> str:
    """Unwrap known outbound redirector URLs (e.g. link.zhihu.com/?target=..., google.com/url?q=...)."""
    current = (url or "").strip()
    if not current:
        return ""
    for _ in range(max_depth):
        candidate = current if "://" in current else f"https://{current}"
        parsed = urlparse(candidate)
        host = (parsed.hostname or "").lower().strip(".")
        if host.startswith("www."):
            host = host[4:]
        param_names = REDIRECT_WRAPPER_PARAMS.get(host)
        if not param_names:
            break
        # For google.com and steamcommunity.com, only unwrap explicit redirect paths
        path_lower = (parsed.path or "").lower()
        if host == "google.com" and not path_lower.startswith("/url"):
            break
        if host == "steamcommunity.com" and "linkfilter" not in path_lower:
            break
        qs = parse_qs(parsed.query)
        extracted = None
        for p in param_names:
            vals = qs.get(p)
            if vals and vals[0].strip():
                decoded = unquote(vals[0].strip())
                if decoded.startswith(("http://", "https://")):
                    extracted = decoded
                    break
        if not extracted or extracted == current:
            break
        current = extracted
    return current


def normalize_domain(url_or_domain: str) -> str:
    """Extract lowercase hostname without leading 'www.' or port (unwrapping redirects first)."""
    if not url_or_domain:
        return ""
    raw = unwrap_redirect_url(url_or_domain.strip())
    if "://" not in raw:
        raw = "https://" + raw
    parsed = urlparse(raw)
    host = (parsed.hostname or "").lower().strip(".")
    if host.startswith("www."):
        host = host[4:]
    return host


def _domain_matches(host: str, domain_set: Iterable[str]) -> Optional[str]:
    """Return the matched domain if host equals or is a subdomain of any item."""
    if not host:
        return None
    for candidate in domain_set:
        cand = candidate.lower().strip(".")
        if cand.startswith("www."):
            cand = cand[4:]
        if host == cand or host.endswith("." + cand):
            return cand
    return None


def _matches_suffix(host: str, suffixes: Sequence[str]) -> Optional[str]:
    for suffix in suffixes:
        if host.endswith(suffix):
            return suffix
    return None


def classify_source(
    url: str,
    title: str = "",
    text: str = "",
    outbound_links: Optional[Sequence[str]] = None,
    target_domains: Optional[Sequence[str]] = None,
    preset: Optional[str] = None,
) -> SourceTierResult:
    """Classify a candidate web source into Tier 1, 2, 3, or 4.

    Args:
        url: Full URL (or domain string) of the source.
        title: Optional page title or search result title.
        text: Optional snippet or extracted body text.
        outbound_links: Optional list of outbound URLs found in the page.
        target_domains: Optional official domain(s) of the researched entity
            (e.g. ``["keyence.com", "keyence.co.jp"]``) so official company IR,
            changelogs, or product specs are recognized as Tier 1.
        preset: Optional workflow preset (``b2b_due_diligence``,
            ``competitor_channel_intel``, ``regulatory_compliance``).

    Returns:
        SourceTierResult with tier (1-4), authority_score (0.0-1.0), category,
        explainable reasons, and provenance notes.
    """
    raw_url = unwrap_redirect_url((url or "").strip())
    parsed = urlparse(raw_url if "://" in raw_url else f"https://{raw_url}")
    raw_host = (parsed.hostname or "").lower().strip(".")
    host = normalize_domain(raw_url)
    path = parsed.path or "/"
    title_str = (title or "").strip()
    combined_title_url = f"{title_str} {path}"
    reasons: List[str] = []
    notes: List[str] = []

    if not host:
        return SourceTierResult(
            url=raw_url,
            domain="",
            tier=4,
            tier_label=TIER_LABELS[4],
            authority_score=0.05,
            category="invalid_url",
            reasons=["Missing or unparseable URL/hostname."],
            provenance_notes=["Cannot verify source provenance without a valid domain."],
        )

    # 1. Explicit Tier 4 host+path overrides (e.g. forbes.com/advisor, 163.com/dy)
    for bad_host, bad_path_re in TIER4_HOST_PATH_PATTERNS:
        if (host == bad_host or host.endswith("." + bad_host)) and bad_path_re.search(path):
            reasons.append(f"Matched known affiliate/contributor/aggregator section on {bad_host}.")
            notes.append("Treat as commercial/syndicated content; locate primary source.")
            return SourceTierResult(
                url=raw_url,
                domain=host,
                tier=4,
                tier_label=TIER_LABELS[4],
                authority_score=0.15,
                category="affiliate_or_syndicated_section",
                reasons=reasons,
                provenance_notes=notes,
            )

    # 2. Explicit Tier 4 Press-Release Wires
    matched = _domain_matches(host, TIER4_PR_WIRE_DOMAINS)
    if matched:
        reasons.append(f"Domain '{matched}' is a paid press-release distribution wire.")
        notes.append(
            "Self-published PR wire; do NOT count as independent verification. "
            "Follow links to official IR filings or regulatory records."
        )
        return SourceTierResult(
            url=raw_url,
            domain=host,
            tier=4,
            tier_label=TIER_LABELS[4],
            authority_score=0.20,
            category="pr_wire",
            reasons=reasons,
            provenance_notes=notes,
        )

    # 3. Tier 1 Peer-Reviewed Research & Preprints (check before broad gov domains like nih.gov)
    matched = _domain_matches(host, TIER1_PEER_REVIEWED_DOMAINS)
    if matched:
        reasons.append(f"Matched peer-reviewed academic/journal publisher '{matched}'.")
        return SourceTierResult(
            url=raw_url,
            domain=host,
            tier=1,
            tier_label=TIER_LABELS[1],
            authority_score=0.93,
            category="peer_reviewed",
            reasons=reasons,
            provenance_notes=notes,
        )

    matched = _domain_matches(host, TIER1_PREPRINT_DOMAINS)
    if matched:
        reasons.append(f"Matched primary research preprint repository '{matched}'.")
        notes.append("Preprint repository: primary author paper, but verify peer-review status.")
        return SourceTierResult(
            url=raw_url,
            domain=host,
            tier=1,
            tier_label=TIER_LABELS[1],
            authority_score=0.85,
            category="preprint",
            reasons=reasons,
            provenance_notes=notes,
        )

    # 4. Tier 1 Government / Regulatory / Statutory Registries
    matched = _domain_matches(host, TIER1_REGULATORY_AND_STATUTORY_DOMAINS)
    if matched:
        reasons.append(f"Matched authoritative regulatory/statutory portal '{matched}'.")
        if preset == "regulatory_compliance":
            notes.append("Directly satisfies regulatory_compliance Tier-1 source requirement.")
        return SourceTierResult(
            url=raw_url,
            domain=host,
            tier=1,
            tier_label=TIER_LABELS[1],
            authority_score=0.98,
            category="government_regulatory",
            reasons=reasons,
            provenance_notes=notes,
        )

    gov_suffix = _matches_suffix(host, GOV_TLD_SUFFIXES)
    if gov_suffix:
        reasons.append(f"Official government/intergovernmental TLD suffix '{gov_suffix}'.")
        return SourceTierResult(
            url=raw_url,
            domain=host,
            tier=1,
            tier_label=TIER_LABELS[1],
            authority_score=0.96,
            category="government_regulatory",
            reasons=reasons,
            provenance_notes=notes,
        )

    if JAPAN_PREFECTURE_HOST_PATTERN.match(host):
        reasons.append("Official Japanese prefectural government domain ('pref.*.jp').")
        return SourceTierResult(
            url=raw_url,
            domain=host,
            tier=1,
            tier_label=TIER_LABELS[1],
            authority_score=0.95,
            category="government_regulatory",
            reasons=reasons,
            provenance_notes=notes,
        )

    # 5. Official Entity Target Domains (when provided by agent/user)
    if target_domains:
        normalized_targets = [normalize_domain(d) for d in target_domains if d]
        matched_target = _domain_matches(host, normalized_targets)
        if matched_target:
            reasons.append(f"Matches target entity official domain '{matched_target}'.")
            is_official_doc = bool(
                OFFICIAL_PATH_PATTERN.search(path)
                or path.lower().endswith(".pdf")
                or any(raw_host.startswith(p) for p in OFFICIAL_SUBDOMAIN_PREFIXES)
            )
            if not is_official_doc and CORPORATE_MARKETING_PATH_PATTERN.search(path):
                reasons.append("First-party marketing/blog/comparison path detected on official domain.")
                notes.append(
                    "First-party vendor marketing/comparison page: inherently biased; "
                    "verify competitive claims against independent Tier 1/2 sources."
                )
                return SourceTierResult(
                    url=raw_url,
                    domain=host,
                    tier=2,
                    tier_label=TIER_LABELS[2],
                    authority_score=0.62,
                    category="official_entity_marketing",
                    reasons=reasons,
                    provenance_notes=notes,
                )
            if is_official_doc:
                reasons.append("Official IR/documentation/changelog path or subdomain detected.")
                score = 0.92
            else:
                score = 0.86
            notes.append(
                "First-party entity source: authoritative for official specs/filings, "
                "but cross-check promotional claims against independent Tier 1/2 sources."
            )
            return SourceTierResult(
                url=raw_url,
                domain=host,
                tier=1,
                tier_label=TIER_LABELS[1],
                authority_score=score,
                category="official_entity_primary",
                reasons=reasons,
                provenance_notes=notes,
            )

    # 6. Academic institution domains (.edu / .ac.jp / .ac.uk etc.)
    acad_suffix = _matches_suffix(host, ACADEMIC_TLD_SUFFIXES)
    if acad_suffix:
        reasons.append(f"Academic institution domain suffix '{acad_suffix}'.")
        notes.append("Verify whether page is an official research publication vs. personal/course page.")
        return SourceTierResult(
            url=raw_url,
            domain=host,
            tier=1,
            tier_label=TIER_LABELS[1],
            authority_score=0.86,
            category="academic_institution",
            reasons=reasons,
            provenance_notes=notes,
        )

    # 7. Special handling for GitHub/GitLab (releases/docs vs. community issues)
    if host in ("github.com", "gitlab.com"):
        if GITHUB_PRIMARY_PATH_PATTERN.search(path):
            reasons.append(f"Official repository release/source/advisory page on {host}.")
            return SourceTierResult(
                url=raw_url,
                domain=host,
                tier=1,
                tier_label=TIER_LABELS[1],
                authority_score=0.88,
                category="official_docs_or_release",
                reasons=reasons,
                provenance_notes=notes,
            )
        if GITHUB_COMMUNITY_PATH_PATTERN.search(path):
            reasons.append(f"Developer issue/discussion thread on {host} (first-hand field evidence).")
            notes.append("Useful for technical bugs/workarounds; verify official status in releases/docs.")
            return SourceTierResult(
                url=raw_url,
                domain=host,
                tier=3,
                tier_label=TIER_LABELS[3],
                authority_score=0.55,
                category="community_field",
                reasons=reasons,
                provenance_notes=notes,
            )

    # 8. Explicit Tier 4 Content Farms & Aggregator Portals
    matched = _domain_matches(host, TIER4_CONTENT_FARM_AND_AGGREGATOR_DOMAINS)
    if matched:
        # Check whether a creator-platform post cites verifiable Tier 1/2 primary links
        # without SEO listicle bait -> retain as Tier 3 lead ("follow the receipt, not the person")
        if (
            matched in CREATOR_PROMOTABLE_DOMAINS
            and outbound_links
            and not SEO_LISTICLE_URL_OR_TITLE_PATTERN.search(combined_title_url)
        ):
            primary_receipts = []
            for link in outbound_links:
                unwrapped = unwrap_redirect_url(str(link))
                link_host = normalize_domain(unwrapped)
                if not link_host or link_host == host:
                    continue
                link_tier = classify_source(unwrapped, target_domains=target_domains, preset=preset)
                if link_tier.tier <= 2:
                    primary_receipts.append(link_host)
            if primary_receipts:
                unique_receipts = sorted(set(primary_receipts))[:3]
                reasons.append(
                    f"Creator post on '{matched}' backed by Tier 1/2 primary citation(s): {', '.join(unique_receipts)}."
                )
                notes.append(
                    "Retained as Tier 3 expert/creator lead because primary receipts are linked. "
                    "Do NOT treat the creator's verdict as authoritative; inspect the linked Tier 1/2 sources directly."
                )
                return SourceTierResult(
                    url=raw_url,
                    domain=host,
                    tier=3,
                    tier_label=TIER_LABELS[3],
                    authority_score=0.48,
                    category="primary_backed_creator_lead",
                    reasons=reasons,
                    provenance_notes=notes,
                )

        reasons.append(f"Domain '{matched}' is a known secondary aggregator, UGC repost portal, or affiliate listicle site.")
        if outbound_links:
            notes.append("Extract any upstream primary links and verify directly instead of citing this page.")
        else:
            notes.append("No primary outbound citations detected; high risk of circular reporting or SEO slop.")
        return SourceTierResult(
            url=raw_url,
            domain=host,
            tier=4,
            tier_label=TIER_LABELS[4],
            authority_score=0.18,
            category="content_farm_aggregator",
            reasons=reasons,
            provenance_notes=notes,
        )

    # 9. Tier 2 Reputable News & Financial Press
    matched = _domain_matches(host, TIER2_NEWS_AND_FINANCIAL_DOMAINS)
    if matched:
        reasons.append(f"Matched reputable news wire / financial press '{matched}'.")
        notes.append("Strong secondary reporting; still check for links to underlying filings or official statements.")
        return SourceTierResult(
            url=raw_url,
            domain=host,
            tier=2,
            tier_label=TIER_LABELS[2],
            authority_score=0.78,
            category="reputable_press",
            reasons=reasons,
            provenance_notes=notes,
        )

    # 10. Tier 2 Industry Research / Testing Labs / Corporate Registries
    matched = _domain_matches(host, TIER2_RESEARCH_AND_REGISTRY_DOMAINS)
    if matched:
        reasons.append(f"Matched recognized research, testing lab, or corporate database '{matched}'.")
        if matched == "statista.com":
            notes.append("Statista aggregates third-party statistics — trace the original primary source cited.")
        elif matched in ("tianyancha.com", "qichacha.com", "qcc.com", "opencorporates.com", "dnb.com"):
            notes.append("Commercial corporate registry aggregator — cross-verify key filings against official registries (GSXT/EDINET/SEC/NTA).")
        return SourceTierResult(
            url=raw_url,
            domain=host,
            tier=2,
            tier_label=TIER_LABELS[2],
            authority_score=0.74,
            category="industry_research_or_registry",
            reasons=reasons,
            provenance_notes=notes,
        )

    # 11. Tier 3 First-Hand Community & Field Evidence
    matched = _domain_matches(host, TIER3_COMMUNITY_DOMAINS)
    if matched:
        reasons.append(f"Matched first-hand community / user review platform '{matched}'.")
        if "wikipedia.org" in matched:
            category = "reference_wiki"
            notes.append("Tertiary encyclopedia — do not cite as authoritative; follow reference footnotes to Tier 1/2 sources.")
            score = 0.45
        else:
            category = "community_field"
            if preset == "competitor_channel_intel":
                notes.append("Valuable for real user pain points & channel feedback; not authoritative for legal/financial stats.")
                score = 0.58
            else:
                notes.append("Field evidence / user discussion; corroborate factual/regulatory claims with Tier 1/2 sources.")
                score = 0.50
        return SourceTierResult(
            url=raw_url,
            domain=host,
            tier=3,
            tier_label=TIER_LABELS[3],
            authority_score=score,
            category=category,
            reasons=reasons,
            provenance_notes=notes,
        )

    # 12. Heuristic classification for unknown domains
    if SEO_LISTICLE_URL_OR_TITLE_PATTERN.search(combined_title_url):
        reasons.append("Unknown domain with SEO listicle / affiliate ranking URL or title pattern.")
        notes.append("Likely SEO/GEO content farm; exclude unless an upstream primary source is traced.")
        return SourceTierResult(
            url=raw_url,
            domain=host,
            tier=4,
            tier_label=TIER_LABELS[4],
            authority_score=0.15,
            category="suspected_seo_listicle",
            reasons=reasons,
            provenance_notes=notes,
        )

    if any(raw_host.startswith(prefix) for prefix in OFFICIAL_SUBDOMAIN_PREFIXES) or (
        OFFICIAL_PATH_PATTERN.search(path) and (path.lower().endswith(".pdf") or "/docs" in path.lower() or "/ir" in path.lower())
    ):
        reasons.append("Official documentation, developer portal, or IR subdomain/path pattern on non-farm domain.")
        notes.append("Verify that the root domain genuinely belongs to the official organization.")
        return SourceTierResult(
            url=raw_url,
            domain=host,
            tier=1,
            tier_label=TIER_LABELS[1],
            authority_score=0.82,
            category="official_docs_or_ir",
            reasons=reasons,
            provenance_notes=notes,
        )

    if path.lower().endswith(".pdf") and OFFICIAL_PATH_PATTERN.search(path):
        reasons.append("PDF document under official/filing-like path.")
        return SourceTierResult(
            url=raw_url,
            domain=host,
            tier=2,
            tier_label=TIER_LABELS[2],
            authority_score=0.65,
            category="unverified_document_pdf",
            reasons=reasons,
            provenance_notes=["Confirm publishing domain ownership before treating as Tier 1."],
        )

    # Default fallback: unknown unverified domain -> Tier 4
    reasons.append("Unrecognized domain with no authoritative registry, academic, or official-doc signals.")
    notes.append(
        "Defaulted to Tier 4 (unverified). If this is the official website of the researched entity, "
        "pass it via --target-domain to promote to Tier 1."
    )
    return SourceTierResult(
        url=raw_url,
        domain=host,
        tier=4,
        tier_label=TIER_LABELS[4],
        authority_score=0.30,
        category="unknown_unverified",
        reasons=reasons,
        provenance_notes=notes,
    )
