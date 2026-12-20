"""Near-duplicate clustering, origin collapse, and upstream citation tracing.

Solves circular reporting ("5 reposts = 5 independent confirmations") by:
1. Computing multilingual (EN/ZH/JA) text fingerprints: n-gram shingles,
   64-bit SimHash, and pure-Python TF-IDF cosine similarity.
2. Extracting outbound URLs, DOIs, regulatory/filing IDs, and publication dates
   to detect shared upstream origins and direct citation chains.
3. Collapsing near-duplicate / co-citing secondary copies into independent
   origin clusters and selecting the earliest/highest-authority parent.
4. Surfacing unvisited Tier 1/2 `upstream_leads` that an agent should fetch
   next before synthesizing an answer.
"""

from __future__ import annotations

import hashlib
import math
import re
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set, Tuple
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from scripts.source_tier import SourceTierResult, classify_source, normalize_domain, unwrap_redirect_url


# Tracking query params to strip when canonicalizing URLs
TRACKING_QUERY_PARAMS = {
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_term",
    "utm_content",
    "utm_id",
    "fbclid",
    "gclid",
    "msclkid",
    "mc_cid",
    "mc_eid",
    "ref",
    "ref_src",
    "spm",
    "from",
    "isappinstalled",
    "share",
    "source",
}

SOCIAL_SHARE_DOMAINS = {
    "facebook.com",
    "sharer.php",
    "twitter.com",
    "x.com",
    "t.co",
    "linkedin.com",
    "pinterest.com",
    "whatsapp.com",
    "line.me",
    "weibo.com",
    "service.weibo.com",
    "b.hatena.ne.jp",
    "instagram.com",
    "tiktok.com",
}

URL_IN_TEXT_RE = re.compile(r"https?://[^\s<>\"'\)\]\u3000-\u303f\uff00-\uffef]+", re.IGNORECASE)
DOI_RE = re.compile(r"\b(10\.\d{4,9}/[-._;()/:A-Za-z0-9]+)\b")
# Regulatory / filing reference patterns (FDA 510(k)/PMA, PMDA/JP approval, SEC CIK/Form, Federal Register)
REGULATORY_ID_RE = re.compile(
    r"\b(?:K\d{6}|DEN\d{6}|P\d{6}|NCT\d{8}|"
    r"FR\s?Doc\.?\s?\d{4}-\d{4,6}|"
    r"Section\s?301\s?(?:List\s?[1-4][AB]?)|"
    r"MDR\s?2017/745|IVDR\s?2017/746)\b",
    re.IGNORECASE,
)
JP_APPROVAL_ID_RE = re.compile(r"(?:承認番号|認証番号|届出番号)[:：\s]*([0-9A-Za-z\-]{8,20})")
# Mentioned authoritative domains in prose even without https://
MENTIONED_PRIMARY_DOMAIN_RE = re.compile(
    r"\b([a-z0-9-]+\.(?:gov|go\.jp|gov\.uk|gov\.cn|europa\.eu|who\.int|wto\.org|oecd\.org|iso\.org))\b",
    re.IGNORECASE,
)

# Lightweight PR/seeding cues for standalone coordinated launch-wave detection
LAUNCH_WAVE_SEEDING_RE = re.compile(
    r"(?:"
    r"#(?:ad|sponsored|pr|collab)\b|(?<!not\s)\b(?:review\s+unit|early\s+access|embargo|sponsored\s+by|paid\s+promotion|use\s+code|affiliate)\b|"
    r"送测|样机|工程机|抢先体验|抢先开箱|首发评测|首发开箱|提前拿到|(?<![非无不没是])(?:恰饭|商单|商务合作)|团购|专属优惠|优惠码|领券|"
    r"先行レビュー|発売前レビュー|提供品|サンプル提供|案件(?!では(?:ありません|ない)|じゃない)|タイアップ|アフィリエイト"
    r")",
    re.IGNORECASE,
)

# Cross-lingual named upstream attribution patterns (EN / ZH / JA)
NAMED_UPSTREAM_ATTRIBUTION: Dict[str, re.Pattern[str]] = {
    "reuters.com": re.compile(r"\breuters\b|路透社?|ロイター", re.IGNORECASE),
    "bloomberg.com": re.compile(r"\bbloomberg\b|彭博社?|ブルームバーグ", re.IGNORECASE),
    "nikkei.com": re.compile(r"\bnikkei\b|日经(?:新闻|亚洲)?|日本经济新闻|日経(?:新聞)?", re.IGNORECASE),
    "ft.com": re.compile(r"\bfinancial\s+times\b|金融时报|フィナンシャル・?タイムズ", re.IGNORECASE),
    "wsj.com": re.compile(r"\bwall\s+street\s+journal\b|\bwsj\b|华尔街日报|ウォール・?ストリート・?ジャーナル", re.IGNORECASE),
    "pmda.go.jp": re.compile(r"\bpmda\b|医药品医疗器械综合机构|医薬品医療機器総合機構", re.IGNORECASE),
    "fda.gov": re.compile(r"\bfda\b|美国药监局|美国食品药品监督管理局", re.IGNORECASE),
    "ustr.gov": re.compile(r"\bustr\b|美国贸易代表办公室", re.IGNORECASE),
    "mhlw.go.jp": re.compile(r"\bmhlw\b|厚生劳动省|厚生労働省", re.IGNORECASE),
    "sec.gov": re.compile(r"\bsec\b(?:\s+filing|\s+edgar)?|美国证监会", re.IGNORECASE),
    "nmpa.gov.cn": re.compile(r"\bnmpa\b|国家药监局", re.IGNORECASE),
}

# Numeric anchors (percentages, decimals, multi-digit quantities/codes — excluding plain 4-digit years)
NUMERIC_ANCHOR_RE = re.compile(r"(?<![A-Za-z0-9])(\d[\d,]*(?:\.\d+)?%?)(?![A-Za-z0-9])")
COMMON_YEAR_STRS = {str(y) for y in range(2015, 2032)}

# CJK Unicode ranges: Hanzi/Kanji + Hiragana + Katakana
CJK_SEQ_RE = re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff]+")
LATIN_WORD_RE = re.compile(r"[a-z0-9][a-z0-9_\-\.]{1,}", re.IGNORECASE)

EN_STOPWORDS = {
    "the", "and", "for", "that", "with", "this", "from", "are", "was", "were",
    "have", "has", "had", "not", "but", "can", "will", "about", "into", "more",
    "their", "they", "them", "its", "also", "been", "being", "than", "then",
    "when", "what", "which", "who", "how", "all", "any", "our", "your", "you",
    "http", "https", "www", "com", "html",
}


@dataclass
class OriginCluster:
    """A collapsed cluster of documents sharing the same upstream origin."""

    cluster_id: str
    parent_id: str
    parent_url: str
    parent_domain: str
    parent_tier: int
    member_ids: List[str]
    member_urls: List[str]
    collapsed_duplicate_count: int
    collapse_reasons: List[str] = field(default_factory=list)
    shared_citations: List[str] = field(default_factory=list)
    earliest_published_at: Optional[str] = None

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class UpstreamLead:
    """An unvisited authoritative URL referenced inside candidate sources."""

    url: str
    domain: str
    tier: int
    authority_score: float
    category: str
    cited_by_ids: List[str]
    cited_by_count: int
    source_type: str  # "outbound_link", "inline_url", "doi", "mentioned_domain"

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class CollapseReport:
    """Summary of origin collapsing and independent source counting."""

    raw_source_count: int
    independent_source_count: int
    redundancy_ratio: float
    clusters: List[OriginCluster] = field(default_factory=list)
    upstream_leads: List[UpstreamLead] = field(default_factory=list)
    pairwise_links: List[Dict[str, Any]] = field(default_factory=list)
    coordinated_campaigns: List[Dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "raw_source_count": self.raw_source_count,
            "independent_source_count": self.independent_source_count,
            "redundancy_ratio": self.redundancy_ratio,
            "clusters": [c.to_dict() for c in self.clusters],
            "upstream_leads": [l.to_dict() for l in self.upstream_leads],
            "pairwise_links": self.pairwise_links,
            "coordinated_campaigns": self.coordinated_campaigns,
        }


def clean_fetch_url(url: str) -> str:
    """Unwrap redirects and strip tracking parameters/fragments while preserving original hostname (including www.)."""
    if not url:
        return ""
    raw = unwrap_redirect_url(url.strip().rstrip(".,;)]\"'"))
    if "://" not in raw:
        raw = "https://" + raw
    parsed = urlparse(raw)
    scheme = (parsed.scheme or "https").lower()
    host = (parsed.hostname or "").lower().strip(".")
    port = f":{parsed.port}" if parsed.port and parsed.port not in (80, 443) else ""
    path = re.sub(r"/{2,}", "/", parsed.path or "/")
    query_pairs = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=False)
        if k.lower() not in TRACKING_QUERY_PARAMS
    ]
    query = urlencode(query_pairs)
    return urlunparse((scheme, f"{host}{port}", path, "", query, ""))


def canonicalize_url(url: str) -> str:
    """Normalize a URL for deduplication (unwrap redirects, strip www., fragments, tracking params, trailing slash)."""
    if not url:
        return ""
    raw = unwrap_redirect_url(url.strip().rstrip(".,;)]\"'"))
    if "://" not in raw:
        raw = "https://" + raw
    parsed = urlparse(raw)
    scheme = (parsed.scheme or "https").lower()
    host = (parsed.hostname or "").lower().strip(".")
    if host.startswith("www."):
        host = host[4:]
    port = f":{parsed.port}" if parsed.port and parsed.port not in (80, 443) else ""
    path = re.sub(r"/{2,}", "/", parsed.path or "/")
    if path != "/" and path.endswith("/"):
        path = path[:-1]
    query_pairs = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=False)
        if k.lower() not in TRACKING_QUERY_PARAMS
    ]
    query_pairs.sort()
    query = urlencode(query_pairs)
    return urlunparse((scheme, f"{host}{port}", path, "", query, ""))


def parse_timestamp(value: Optional[str]) -> Optional[datetime]:
    """Parse common ISO-8601 / RFC / CJK date strings into UTC datetime."""
    if not value or not isinstance(value, str):
        return None
    s = value.strip()
    if not s:
        return None

    # Handle ISO 8601 directly
    iso_candidate = s.replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(iso_candidate)
        if dt.tzinfo is None:
            return dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        pass

    # Handle CJK formats like 2025年03月14日 or 2025年3月14日
    m_cjk = re.search(r"(20\d{2}|19\d{2})\s*[年/\-\.]\s*(\d{1,2})\s*[月/\-\.]\s*(\d{1,2})", s)
    if m_cjk:
        try:
            y, mo, d = int(m_cjk.group(1)), int(m_cjk.group(2)), int(m_cjk.group(3))
            return datetime(y, mo, d, tzinfo=timezone.utc)
        except ValueError:
            pass

    for fmt in (
        "%Y-%m-%d",
        "%Y/%m/%d",
        "%B %d, %Y",
        "%b %d, %Y",
        "%d %B %Y",
        "%d %b %Y",
        "%a, %d %b %Y %H:%M:%S %Z",
    ):
        try:
            return datetime.strptime(s, fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return None


def _normalize_text(text: str) -> str:
    cleaned = URL_IN_TEXT_RE.sub(" ", text or "")
    cleaned = cleaned.lower()
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def extract_tokens(text: str) -> List[str]:
    """Extract multilingual tokens (Latin words + CJK character bigrams)."""
    norm = _normalize_text(text)
    if not norm:
        return []
    tokens: List[str] = []

    # Latin / alphanumeric words
    for word in LATIN_WORD_RE.findall(norm):
        w = word.strip(".-_")
        if len(w) >= 2 and w not in EN_STOPWORDS:
            tokens.append(w)

    # CJK overlapping bigrams (and single char fallback for 1-char sequences)
    for seq in CJK_SEQ_RE.findall(norm):
        if len(seq) == 1:
            tokens.append(seq)
        else:
            for i in range(len(seq) - 1):
                tokens.append(seq[i : i + 2])
    return tokens


def extract_shingles(text: str, word_k: int = 3, cjk_k: int = 3) -> Set[str]:
    """Extract multilingual shingles (word k-grams for Latin, char k-grams for CJK)."""
    norm = _normalize_text(text)
    if not norm:
        return set()
    shingles: Set[str] = set()

    latin_words = [
        w.strip(".-_")
        for w in LATIN_WORD_RE.findall(norm)
        if len(w.strip(".-_")) >= 2 and w.strip(".-_") not in EN_STOPWORDS
    ]
    if len(latin_words) >= word_k:
        for i in range(len(latin_words) - word_k + 1):
            shingles.add(" ".join(latin_words[i : i + word_k]))
    elif len(latin_words) >= 2:
        for i in range(len(latin_words) - 1):
            shingles.add(" ".join(latin_words[i : i + 2]))
    else:
        shingles.update(latin_words)

    for seq in CJK_SEQ_RE.findall(norm):
        if len(seq) >= cjk_k:
            for i in range(len(seq) - cjk_k + 1):
                shingles.add(seq[i : i + cjk_k])
        elif len(seq) >= 2:
            shingles.add(seq)

    return shingles


def compute_simhash(features: Iterable[str], bits: int = 64) -> int:
    """Compute a deterministic 64-bit SimHash fingerprint over string features."""
    counts = Counter(features)
    if not counts:
        return 0
    vec = [0] * bits
    for feat, weight in counts.items():
        digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
        h = int.from_bytes(digest, byteorder="big", signed=False)
        for bit_idx in range(bits):
            if (h >> bit_idx) & 1:
                vec[bit_idx] += weight
            else:
                vec[bit_idx] -= weight
    fingerprint = 0
    for bit_idx, val in enumerate(vec):
        if val > 0:
            fingerprint |= 1 << bit_idx
    return fingerprint


def hamming_distance(a: int, b: int) -> int:
    """Return Hamming distance between two integer fingerprints."""
    return (a ^ b).bit_count()


def jaccard_and_containment(a: Set[str], b: Set[str]) -> Tuple[float, float]:
    """Compute (Jaccard similarity, containment = |A∩B| / min(|A|, |B|))."""
    if not a or not b:
        return 0.0, 0.0
    inter = len(a & b)
    if inter == 0:
        return 0.0, 0.0
    union = len(a | b)
    min_len = min(len(a), len(b))
    return inter / union, inter / min_len


def compute_tfidf_vectors(token_lists: Sequence[List[str]]) -> List[Dict[str, float]]:
    """Compute L2-normalized TF-IDF sparse vectors in pure Python."""
    n_docs = len(token_lists)
    if n_docs == 0:
        return []
    df: Counter[str] = Counter()
    for tokens in token_lists:
        df.update(set(tokens))

    vectors: List[Dict[str, float]] = []
    for tokens in token_lists:
        if not tokens:
            vectors.append({})
            continue
        tf = Counter(tokens)
        vec: Dict[str, float] = {}
        norm_sq = 0.0
        for term, count in tf.items():
            # Smooth IDF so 2-doc collections still preserve discriminating weights
            idf = math.log((n_docs + 1) / (df[term] + 1)) + 1.0
            val = (1.0 + math.log(count)) * idf
            vec[term] = val
            norm_sq += val * val
        norm = math.sqrt(norm_sq) or 1.0
        vectors.append({k: v / norm for k, v in vec.items()})
    return vectors


def cosine_similarity(v1: Dict[str, float], v2: Dict[str, float]) -> float:
    """Dot product of two L2-normalized sparse vectors."""
    if not v1 or not v2:
        return 0.0
    if len(v1) > len(v2):
        v1, v2 = v2, v1
    return sum(val * v2.get(k, 0.0) for k, val in v1.items())


def extract_numeric_anchors(text: str) -> Set[str]:
    """Extract distinctive numeric tokens (stats, tariff rates, codes) normalized without commas."""
    anchors: Set[str] = set()
    for raw in NUMERIC_ANCHOR_RE.findall(text or ""):
        norm = raw.replace(",", "").strip()
        if not norm or norm in COMMON_YEAR_STRS or len(norm) < 2:
            continue
        anchors.add(norm)
        if norm.endswith("%") and len(norm) >= 3:
            anchors.add(norm[:-1])
    return anchors


def extract_named_attributions(text: str) -> Set[str]:
    """Identify authoritative wires/agencies explicitly attributed in EN/ZH/JA text."""
    found: Set[str] = set()
    body = text or ""
    for domain, pat in NAMED_UPSTREAM_ATTRIBUTION.items():
        if pat.search(body):
            found.add(domain)
    return found


def extract_citations(
    text: str,
    outbound_links: Optional[Sequence[str]] = None,
) -> Dict[str, Any]:
    """Extract canonical outbound URLs, fetchable URLs, DOIs, regulatory IDs, and mentioned domains."""
    urls_by_type: Dict[str, str] = {}
    fetch_urls: Dict[str, str] = {}

    for link in outbound_links or []:
        if isinstance(link, str) and link.strip():
            canon = canonicalize_url(link)
            if canon:
                urls_by_type.setdefault(canon, "outbound_link")
                fetch_urls.setdefault(canon, clean_fetch_url(link))

    for inline_url in URL_IN_TEXT_RE.findall(text or ""):
        canon = canonicalize_url(inline_url)
        if canon:
            urls_by_type.setdefault(canon, "inline_url")
            fetch_urls.setdefault(canon, clean_fetch_url(inline_url))

    dois: Set[str] = set()
    for doi in DOI_RE.findall(text or ""):
        clean_doi = doi.rstrip(".,;)]")
        dois.add(clean_doi.lower())
        doi_url = f"https://doi.org/{clean_doi}"
        urls_by_type.setdefault(doi_url, "doi")
        fetch_urls.setdefault(doi_url, doi_url)

    reg_ids: Set[str] = set()
    for rid in REGULATORY_ID_RE.findall(text or ""):
        reg_ids.add(re.sub(r"\s+", " ", rid.strip().upper()))
    for jp_id in JP_APPROVAL_ID_RE.findall(text or ""):
        reg_ids.add(f"JP_REG:{jp_id.strip().upper()}")

    mentioned_domains: Set[str] = set()
    for dom in MENTIONED_PRIMARY_DOMAIN_RE.findall(text or ""):
        norm_dom = normalize_domain(dom)
        if norm_dom:
            mentioned_domains.add(norm_dom)

    return {
        "urls": urls_by_type,
        "fetch_urls": fetch_urls,
        "dois": dois,
        "regulatory_ids": reg_ids,
        "mentioned_domains": mentioned_domains,
    }


class _UnionFind:
    def __init__(self, n: int) -> None:
        self.parent = list(range(n))

    def find(self, x: int) -> int:
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a: int, b: int) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            if ra < rb:
                self.parent[rb] = ra
            else:
                self.parent[ra] = rb


def collapse_sources(
    documents: Sequence[Dict[str, Any]],
    tier_results: Optional[Dict[str, SourceTierResult]] = None,
    target_domains: Optional[Sequence[str]] = None,
    preset: Optional[str] = None,
    seeding_flags: Optional[Dict[str, bool]] = None,
    cosine_threshold: float = 0.48,
    jaccard_threshold: float = 0.35,
    containment_threshold: float = 0.72,
    simhash_max_distance: int = 10,
    launch_wave_max_days: int = 10,
) -> CollapseReport:
    """Cluster near-duplicate & co-citing sources into independent origin clusters.

    Each item in ``documents`` is a dict supporting:
      - ``id`` (optional str; defaults to ``src_1``, ``src_2``, ...)
      - ``url`` (str)
      - ``title`` (optional str)
      - ``text`` or ``snippet`` (optional str)
      - ``outbound_links`` (optional list[str])
      - ``published_at`` (optional ISO/date str)

    Returns:
        CollapseReport with raw count, independent count, redundancy ratio,
        collapsed clusters, and prioritized unvisited Tier 1/2 upstream_leads.
    """
    n = len(documents)
    if n == 0:
        return CollapseReport(
            raw_source_count=0,
            independent_source_count=0,
            redundancy_ratio=0.0,
        )

    # 1. Prepare per-document metadata, fingerprints, and citations
    docs_meta: List[Dict[str, Any]] = []
    token_lists: List[List[str]] = []
    tier_map = tier_results or {}

    for idx, doc in enumerate(documents):
        doc_id = str(doc.get("id") or f"src_{idx + 1}")
        url = str(doc.get("url") or "")
        canon_url = canonicalize_url(url)
        domain = normalize_domain(url)
        title = str(doc.get("title") or "")
        body = str(doc.get("text") or doc.get("snippet") or "")
        is_placeholder_body = body.strip().startswith("[PDF document")
        effective_body = "" if is_placeholder_body else body
        full_text = f"{title}\n{effective_body}".strip()
        outbound = doc.get("outbound_links") or []
        pub_raw = doc.get("published_at")
        pub_dt = parse_timestamp(pub_raw)

        tier_res = tier_map.get(doc_id) or classify_source(
            url=url,
            title=title,
            text=body,
            outbound_links=outbound,
            target_domains=target_domains,
            preset=preset,
        )

        tokens = extract_tokens(full_text)
        shingles = extract_shingles(full_text)
        simhash = compute_simhash(shingles if shingles else tokens)
        citations = extract_citations(full_text, outbound)

        # Primary external URLs cited by this doc (Tier 1/2 external links)
        primary_cited_urls: Set[str] = set()
        for cited_url in citations["urls"]:
            cited_dom = normalize_domain(cited_url)
            if not cited_dom or cited_dom == domain or cited_dom in SOCIAL_SHARE_DOMAINS:
                continue
            cited_tier = classify_source(cited_url, target_domains=target_domains, preset=preset)
            if cited_tier.tier <= 2:
                primary_cited_urls.add(cited_url)

        token_lists.append(tokens)
        has_seeding = (
            bool(seeding_flags[doc_id])
            if (seeding_flags is not None and doc_id in seeding_flags)
            else bool(LAUNCH_WAVE_SEEDING_RE.search(full_text))
        )
        docs_meta.append(
            {
                "idx": idx,
                "id": doc_id,
                "url": url,
                "canon_url": canon_url,
                "domain": domain,
                "title": title,
                "text_len": len(full_text),
                "is_placeholder_body": is_placeholder_body,
                "published_at": pub_raw,
                "pub_dt": pub_dt,
                "tier_result": tier_res,
                "shingles": shingles,
                "simhash": simhash,
                "citations": citations,
                "primary_cited_urls": primary_cited_urls,
                "has_seeding": has_seeding,
                "numeric_anchors": extract_numeric_anchors(full_text),
                "named_attributions": extract_named_attributions(full_text),
            }
        )

    tfidf_vectors = compute_tfidf_vectors(token_lists)

    # 2. Pairwise comparison & union-find clustering
    uf = _UnionFind(n)
    pairwise_links: List[Dict[str, Any]] = []
    inbound_citation_counts: Counter[int] = Counter()
    pair_reasons_by_edge: List[Tuple[int, int, List[str], List[str]]] = []

    for i in range(n):
        for j in range(i + 1, n):
            di, dj = docs_meta[i], docs_meta[j]
            reasons: List[str] = []
            shared_cites: List[str] = []

            # (a) Canonical URL match
            if di["canon_url"] and di["canon_url"] == dj["canon_url"]:
                reasons.append("canonical_url_match")

            # (b) Direct citation link between i and j
            i_links = di["citations"]["urls"]
            j_links = dj["citations"]["urls"]
            if dj["canon_url"] and dj["canon_url"] in i_links:
                reasons.append("direct_citation_link")
                inbound_citation_counts[j] += 1
            if di["canon_url"] and di["canon_url"] in j_links:
                reasons.append("direct_citation_link")
                inbound_citation_counts[i] += 1

            # (c) Shared primary citation (DOI, primary Tier 1/2 URL, or regulatory filing ID)
            shared_dois = di["citations"]["dois"] & dj["citations"]["dois"]
            if shared_dois:
                reasons.append("shared_doi")
                shared_cites.extend(sorted(shared_dois))

            shared_primary_urls = di["primary_cited_urls"] & dj["primary_cited_urls"]
            if shared_primary_urls:
                reasons.append("shared_upstream_url")
                shared_cites.extend(sorted(shared_primary_urls))

            shared_reg_ids = di["citations"]["regulatory_ids"] & dj["citations"]["regulatory_ids"]
            # Require at least mild text overlap when collapsing purely on a regulatory ID
            cos = cosine_similarity(tfidf_vectors[i], tfidf_vectors[j])
            jacc, contain = jaccard_and_containment(di["shingles"], dj["shingles"])
            hamm = hamming_distance(di["simhash"], dj["simhash"])

            if shared_reg_ids and (cos >= 0.20 or jacc >= 0.12):
                reasons.append("shared_regulatory_id")
                shared_cites.extend(sorted(shared_reg_ids))

            # (d) Lexical near-duplicate signals (skip when either doc only has a PDF placeholder body)
            if not di["is_placeholder_body"] and not dj["is_placeholder_body"]:
                if cos >= cosine_threshold:
                    reasons.append(f"tfidf_cosine({cos:.2f})")
                if jacc >= jaccard_threshold:
                    reasons.append(f"shingle_jaccard({jacc:.2f})")
                if (
                    min(len(di["shingles"]), len(dj["shingles"])) >= 6
                    and contain >= containment_threshold
                ):
                    reasons.append(f"shingle_containment({contain:.2f})")
                if (
                    min(di["text_len"], dj["text_len"]) >= 80
                    and hamm <= simhash_max_distance
                    and cos >= 0.30
                ):
                    reasons.append(f"simhash_near_dup(hamming={hamm})")

            # (e) Coordinated launch-wave / synchronized KOL PR matrix detection
            if (
                di["tier_result"].tier >= 3
                and dj["tier_result"].tier >= 3
                and di["has_seeding"]
                and dj["has_seeding"]
                and di["pub_dt"] is not None
                and dj["pub_dt"] is not None
            ):
                day_gap = abs((di["pub_dt"] - dj["pub_dt"]).days)
                if day_gap <= launch_wave_max_days and cos >= 0.16:
                    reasons.append(f"coordinated_launch_wave(within_{day_gap}d)")

            # (f) Cross-lingual named attribution collapse (e.g. EN Reuters original + ZH "据路透社报道" translation)
            shared_nums = di["numeric_anchors"] & dj["numeric_anchors"]
            if shared_nums:
                # Direct attribution from doc j to doc i's authoritative wire/agency domain (or vice versa)
                for src_dom, other_idx, target_idx in (
                    (di["domain"], j, i),
                    (dj["domain"], i, j),
                ):
                    for attr_dom in docs_meta[other_idx]["named_attributions"]:
                        if (
                            (src_dom == attr_dom or src_dom.endswith("." + attr_dom))
                            and docs_meta[other_idx]["tier_result"].tier >= 3
                        ):
                            reasons.append(f"cross_lingual_attribution({attr_dom})")
                            inbound_citation_counts[target_idx] += 1
                            shared_cites.append(attr_dom)
                # Two secondary blogs both citing the exact same upstream wire with >=2 shared numeric anchors
                if (
                    di["tier_result"].tier >= 3
                    and dj["tier_result"].tier >= 3
                    and len(shared_nums) >= 2
                ):
                    shared_attrs = di["named_attributions"] & dj["named_attributions"]
                    if shared_attrs:
                        top_attr = sorted(shared_attrs)[0]
                        reasons.append(f"shared_named_attribution({top_attr})")
                        shared_cites.append(top_attr)

            if reasons:
                uf.union(i, j)
                pair_reasons_by_edge.append((i, j, reasons, shared_cites))
                pairwise_links.append(
                    {
                        "source_a": di["id"],
                        "source_b": dj["id"],
                        "cosine": round(cos, 4),
                        "jaccard": round(jacc, 4),
                        "containment": round(contain, 4),
                        "simhash_hamming": hamm,
                        "reasons": sorted(set(reasons)),
                    }
                )

    # 3. Group into clusters & select authoritative/earliest upstream parent
    groups: Dict[int, List[int]] = defaultdict(list)
    for idx in range(n):
        groups[uf.find(idx)].append(idx)

    # Map edge reasons/citations to their final cluster root
    cluster_reasons: Dict[int, Set[str]] = defaultdict(set)
    cluster_shared_cites: Dict[int, Set[str]] = defaultdict(set)
    for i, _j, reasons, shared_cites in pair_reasons_by_edge:
        root = uf.find(i)
        cluster_reasons[root].update(reasons)
        cluster_shared_cites[root].update(shared_cites)

    clusters: List[OriginCluster] = []
    max_dt = datetime(9999, 12, 31, tzinfo=timezone.utc)

    for c_idx, (root, member_indices) in enumerate(sorted(groups.items()), start=1):
        # Rank candidate parents: lowest tier -> most inbound citations -> earliest date -> highest authority -> longest text
        def _parent_sort_key(m_idx: int) -> Tuple[int, int, datetime, float, int]:
            dm = docs_meta[m_idx]
            tr: SourceTierResult = dm["tier_result"]
            dt = dm["pub_dt"] or max_dt
            return (
                tr.tier,
                -inbound_citation_counts[m_idx],
                dt,
                -tr.authority_score,
                -dm["text_len"],
            )

        ranked_members = sorted(member_indices, key=_parent_sort_key)
        parent_meta = docs_meta[ranked_members[0]]
        parent_tier: SourceTierResult = parent_meta["tier_result"]

        valid_dts = [docs_meta[m]["pub_dt"] for m in member_indices if docs_meta[m]["pub_dt"] is not None]
        earliest_iso = min(valid_dts).strftime("%Y-%m-%d") if valid_dts else None

        clusters.append(
            OriginCluster(
                cluster_id=f"cluster_{c_idx}",
                parent_id=parent_meta["id"],
                parent_url=parent_meta["url"],
                parent_domain=parent_meta["domain"],
                parent_tier=parent_tier.tier,
                member_ids=[docs_meta[m]["id"] for m in ranked_members],
                member_urls=[docs_meta[m]["url"] for m in ranked_members],
                collapsed_duplicate_count=len(member_indices) - 1,
                collapse_reasons=sorted(cluster_reasons[root]),
                shared_citations=sorted(cluster_shared_cites[root]),
                earliest_published_at=earliest_iso,
            )
        )

    # Sort clusters so highest-authority (lowest tier) clusters appear first
    clusters.sort(key=lambda c: (c.parent_tier, -len(c.member_ids), c.cluster_id))

    coordinated_campaigns: List[Dict[str, Any]] = []
    for c in clusters:
        wave_reasons = [r for r in c.collapse_reasons if r.startswith("coordinated_launch_wave")]
        if wave_reasons and c.collapsed_duplicate_count > 0:
            coordinated_campaigns.append(
                {
                    "cluster_id": c.cluster_id,
                    "member_ids": c.member_ids,
                    "member_count": len(c.member_ids),
                    "earliest_published_at": c.earliest_published_at,
                    "reasons": wave_reasons,
                    "note": (
                        f"{len(c.member_ids)} creator/promotional posts clustered in a synchronized launch window; "
                        "counted as 1 coordinated PR campaign rather than independent endorsements."
                    ),
                }
            )

    # 4. Aggregate unvisited Tier 1/2 upstream_leads
    visited_canon_urls = {dm["canon_url"] for dm in docs_meta if dm["canon_url"]}
    visited_domains = {dm["domain"] for dm in docs_meta if dm["domain"]}

    lead_citations: Dict[str, Dict[str, Any]] = {}
    for dm in docs_meta:
        src_id = dm["id"]
        src_dom = dm["domain"]

        # Concrete outbound URLs / inline URLs / DOIs
        for cited_url, src_type in dm["citations"]["urls"].items():
            if cited_url in visited_canon_urls:
                continue
            cited_dom = normalize_domain(cited_url)
            if not cited_dom or cited_dom in SOCIAL_SHARE_DOMAINS:
                continue
            # Ignore same-domain navigation links unless coming from a PR wire
            if cited_dom == src_dom:
                continue
            tier_res = classify_source(cited_url, target_domains=target_domains, preset=preset)
            if tier_res.tier > 2:
                continue
            entry = lead_citations.setdefault(
                cited_url,
                {
                    "url": dm["citations"]["fetch_urls"].get(cited_url, cited_url),
                    "domain": tier_res.domain,
                    "tier": tier_res.tier,
                    "authority_score": tier_res.authority_score,
                    "category": tier_res.category,
                    "cited_by_ids": [],
                    "source_type": src_type,
                },
            )
            if src_id not in entry["cited_by_ids"]:
                entry["cited_by_ids"].append(src_id)

        # Named authoritative domains mentioned in text (e.g. "according to pmda.go.jp")
        for dom in dm["citations"]["mentioned_domains"]:
            if dom in visited_domains or dom == src_dom:
                continue
            synthetic_url = f"https://{dom}"
            # Skip if we already have a concrete deep URL on this exact domain
            if any(normalize_domain(u) == dom for u in lead_citations):
                continue
            tier_res = classify_source(synthetic_url, target_domains=target_domains, preset=preset)
            if tier_res.tier > 1:
                continue
            entry = lead_citations.setdefault(
                synthetic_url,
                {
                    "url": synthetic_url,
                    "domain": tier_res.domain,
                    "tier": tier_res.tier,
                    "authority_score": tier_res.authority_score,
                    "category": tier_res.category,
                    "cited_by_ids": [],
                    "source_type": "mentioned_domain",
                },
            )
            if src_id not in entry["cited_by_ids"]:
                entry["cited_by_ids"].append(src_id)

    upstream_leads = [
        UpstreamLead(
            url=info["url"],
            domain=info["domain"],
            tier=info["tier"],
            authority_score=info["authority_score"],
            category=info["category"],
            cited_by_ids=info["cited_by_ids"],
            cited_by_count=len(info["cited_by_ids"]),
            source_type=info["source_type"],
        )
        for info in lead_citations.values()
    ]
    upstream_leads.sort(
        key=lambda lead: (
            lead.tier,
            0 if lead.source_type != "mentioned_domain" else 1,
            -lead.cited_by_count,
            -lead.authority_score,
            lead.url,
        )
    )

    independent_count = len(clusters)
    redundancy_ratio = round(1.0 - (independent_count / n), 4) if n > 0 else 0.0

    return CollapseReport(
        raw_source_count=n,
        independent_source_count=independent_count,
        redundancy_ratio=redundancy_ratio,
        clusters=clusters,
        upstream_leads=upstream_leads,
        pairwise_links=pairwise_links,
        coordinated_campaigns=coordinated_campaigns,
    )
