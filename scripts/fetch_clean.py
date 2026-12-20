"""Lightweight URL fetcher and structured HTML content extractor.

Separates pure HTML parsing (``extract_document_from_html``) from HTTP network
I/O (``fetch_and_extract``) so extraction logic can be tested 100% offline.

Extracts:
  - ``title`` (from og:title / <title> / <h1>)
  - ``canonical_url`` (from <link rel="canonical"> or final URL)
  - ``text`` (cleaned main body text prioritizing <article>/<main>)
  - ``outbound_links`` (resolved external HTTP/HTTPS links found in body)
  - ``published_at`` (JSON-LD, meta tags, <time>, or CJK/ISO date patterns)
  - ``author`` (JSON-LD, meta author, or byline elements)
"""

from __future__ import annotations

import json
import re
import sys
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup, Tag

from scripts.origin_collapse import canonicalize_url, clean_fetch_url, parse_timestamp
from scripts.source_tier import normalize_domain

try:
    import requests
except ImportError:  # pragma: no cover - optional if only offline HTML parsing is used
    requests = None  # type: ignore


DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (compatible; UpstreamVerifySkill/0.1; "
    "+https://github.com/upstream-verify-skill)"
)
MAX_RESPONSE_BYTES = 2 * 1024 * 1024  # 2 MB safety cap

NOISE_TAGS = (
    "script",
    "style",
    "noscript",
    "svg",
    "iframe",
    "canvas",
    "form",
    "button",
    "input",
    "nav",
    "footer",
    "aside",
    "header",
)

DATE_META_NAMES = (
    "article:published_time",
    "og:published_time",
    "publishdate",
    "publish-date",
    "pubdate",
    "date",
    "dc.date",
    "dc.date.issued",
    "dcterms.created",
    "sailthru.date",
    "parsely-pub-date",
    "bytedance:published_time",
)

AUTHOR_META_NAMES = (
    "author",
    "article:author",
    "dc.creator",
    "dcterms.creator",
    "byl",
    "parsely-author",
    "twitter:creator",
)

INLINE_DATE_RE = re.compile(
    r"(?:20\d{2}|19\d{2})[-/年\.]\s*\d{1,2}[-/月\.]\s*\d{1,2}日?"
)


@dataclass
class FetchedDocument:
    """Normalized structured representation of a fetched/parsed web page."""

    url: str
    final_url: str
    canonical_url: Optional[str] = None
    title: str = ""
    text: str = ""
    outbound_links: List[str] = field(default_factory=list)
    published_at: Optional[str] = None
    author: Optional[str] = None
    status_code: Optional[int] = None
    content_type: Optional[str] = None
    error: Optional[str] = None

    def to_dict(self) -> dict:
        return asdict(self)


def _extract_json_ld_metadata(soup: BeautifulSoup) -> Tuple[Optional[str], Optional[str]]:
    """Extract (published_at, author) from embedded JSON-LD blocks if present."""
    published: Optional[str] = None
    author: Optional[str] = None

    def _walk(node: Any) -> None:
        nonlocal published, author
        if isinstance(node, list):
            for item in node:
                _walk(item)
            return
        if not isinstance(node, dict):
            return
        if not published:
            for key in ("datePublished", "dateCreated", "uploadDate"):
                val = node.get(key)
                if isinstance(val, str) and val.strip():
                    published = val.strip()
                    break
        if not author:
            raw_author = node.get("author")
            if isinstance(raw_author, str) and raw_author.strip():
                author = raw_author.strip()
            elif isinstance(raw_author, dict):
                name = raw_author.get("name")
                if isinstance(name, str) and name.strip():
                    author = name.strip()
            elif isinstance(raw_author, list) and raw_author:
                names = []
                for entry in raw_author:
                    if isinstance(entry, str) and entry.strip():
                        names.append(entry.strip())
                    elif isinstance(entry, dict) and isinstance(entry.get("name"), str):
                        names.append(entry["name"].strip())
                if names:
                    author = ", ".join(names[:3])
        if "@graph" in node:
            _walk(node["@graph"])

    for script in soup.find_all("script", attrs={"type": re.compile(r"application/ld\+json", re.I)}):
        raw = script.string or script.get_text() or ""
        raw = raw.strip()
        if not raw:
            continue
        try:
            data = json.loads(raw)
        except (ValueError, TypeError):
            continue
        _walk(data)
        if published and author:
            break
    return published, author


def _extract_meta_content(soup: BeautifulSoup, keys: Tuple[str, ...]) -> Optional[str]:
    key_set = {k.lower() for k in keys}
    for meta in soup.find_all("meta"):
        name = (meta.get("property") or meta.get("name") or meta.get("itemprop") or "").strip().lower()
        if name in key_set:
            content = (meta.get("content") or "").strip()
            if content:
                return content
    return None


def _select_main_container(soup: BeautifulSoup) -> Tag:
    """Pick the most likely main-article container before stripping boilerplate."""
    for selector in (
        "article",
        "main",
        "[role='main']",
        "#article",
        "#content",
        ".article-content",
        ".post-content",
        ".entry-content",
        ".rich_media_content",
    ):
        candidate = soup.select_one(selector)
        if candidate and len(candidate.get_text(" ", strip=True)) >= 80:
            return candidate
    return soup.body or soup


def extract_document_from_html(
    html: str,
    url: str,
    final_url: Optional[str] = None,
    max_text_chars: int = 12000,
) -> FetchedDocument:
    """Parse raw HTML into clean text, outbound links, title, author, and date."""
    effective_url = final_url or url
    soup = BeautifulSoup(html or "", "html.parser")

    # 1. Canonical URL
    canonical_url: Optional[str] = None
    canon_tag = soup.find("link", rel=lambda r: r and "canonical" in (r if isinstance(r, list) else [r]))
    if canon_tag and canon_tag.get("href"):
        canonical_url = urljoin(effective_url, str(canon_tag["href"]).strip())

    # 2. Title
    title = (
        _extract_meta_content(soup, ("og:title", "twitter:title"))
        or (soup.title.get_text(" ", strip=True) if soup.title else "")
        or ""
    )
    if not title:
        h1 = soup.find("h1")
        if h1:
            title = h1.get_text(" ", strip=True)
    title = re.sub(r"\s+", " ", title).strip()

    # 3. Date & Author (JSON-LD -> meta tags -> semantic HTML)
    ld_date, ld_author = _extract_json_ld_metadata(soup)
    published_at = ld_date or _extract_meta_content(soup, DATE_META_NAMES)
    if not published_at:
        time_tag = soup.find("time")
        if time_tag:
            published_at = (time_tag.get("datetime") or time_tag.get_text(" ", strip=True) or "").strip() or None

    author = ld_author or _extract_meta_content(soup, AUTHOR_META_NAMES)
    if not author:
        byline = soup.select_one("[rel='author'], .author, .byline, [itemprop='author']")
        if byline:
            cand = re.sub(r"\s+", " ", byline.get_text(" ", strip=True)).strip()
            if 1 <= len(cand) <= 80:
                author = cand

    # 4. Select main content container and strip non-content boilerplate
    container = _select_main_container(soup)
    # Work on a detached copy of the container HTML so we don't mutate metadata extraction
    clean_soup = BeautifulSoup(str(container), "html.parser")
    for tag_name in NOISE_TAGS:
        for tag in clean_soup.find_all(tag_name):
            tag.decompose()

    # 5. Extract outbound external links from main body
    source_domain = normalize_domain(effective_url)
    seen_links: set[str] = set()
    outbound_links: List[str] = []
    for a_tag in clean_soup.find_all("a", href=True):
        href = str(a_tag["href"]).strip()
        if not href or href.startswith(("#", "javascript:", "mailto:", "tel:")):
            continue
        abs_url = urljoin(effective_url, href)
        parsed = urlparse(abs_url)
        if parsed.scheme not in ("http", "https"):
            continue
        link_domain = normalize_domain(abs_url)
        if not link_domain or link_domain == source_domain:
            continue
        canon = canonicalize_url(abs_url)
        if canon and canon not in seen_links:
            seen_links.add(canon)
            outbound_links.append(clean_fetch_url(abs_url))

    # 6. Extract clean readable body text
    raw_lines = [
        re.sub(r"\s+", " ", line).strip()
        for line in clean_soup.get_text("\n").splitlines()
    ]
    cleaned_lines = [line for line in raw_lines if line]
    body_text = "\n".join(cleaned_lines)
    if len(body_text) > max_text_chars:
        body_text = body_text[:max_text_chars].rstrip() + "..."

    # Fallback: try to extract an inline publication date from the top of the article
    if not published_at and body_text:
        m_date = INLINE_DATE_RE.search(body_text[:600])
        if m_date:
            parsed_dt = parse_timestamp(m_date.group(0))
            if parsed_dt:
                published_at = parsed_dt.strftime("%Y-%m-%d")

    return FetchedDocument(
        url=url,
        final_url=effective_url,
        canonical_url=canonical_url,
        title=title,
        text=body_text,
        outbound_links=outbound_links,
        published_at=published_at,
        author=author,
    )


def fetch_and_extract(
    url: str,
    timeout: int = 15,
    max_text_chars: int = 12000,
    headers: Optional[Dict[str, str]] = None,
) -> FetchedDocument:
    """Fetch a live URL over HTTP(S) and extract clean text and metadata."""
    if requests is None:
        return FetchedDocument(
            url=url,
            final_url=url,
            error="The 'requests' library is required for live fetching. Install via requirements.txt.",
        )

    req_headers = {
        "User-Agent": DEFAULT_USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9,zh-CN;q=0.8,ja;q=0.7",
    }
    if headers:
        req_headers.update(headers)

    try:
        resp = requests.get(url, headers=req_headers, timeout=timeout, stream=True)
        status_code = resp.status_code
        content_type = resp.headers.get("Content-Type", "")
        final_url = resp.url or url

        if status_code >= 400:
            return FetchedDocument(
                url=url,
                final_url=final_url,
                status_code=status_code,
                content_type=content_type,
                error=f"HTTP {status_code}",
            )

        # Read up to MAX_RESPONSE_BYTES
        chunks: List[bytes] = []
        total = 0
        for chunk in resp.iter_content(chunk_size=16384):
            if not chunk:
                continue
            chunks.append(chunk)
            total += len(chunk)
            if total >= MAX_RESPONSE_BYTES:
                break
        raw_bytes = b"".join(chunks)

        if "pdf" in content_type.lower() or final_url.lower().endswith(".pdf"):
            return FetchedDocument(
                url=url,
                final_url=final_url,
                status_code=status_code,
                content_type=content_type,
                title=final_url.rsplit("/", 1)[-1],
                text="[PDF document — inspect directly or convert to text for full body analysis]",
            )

        # Resolve encoding safely for EN/ZH/JA pages (UTF-8 / Shift_JIS / EUC-JP / GBK)
        encoding = resp.encoding
        if not encoding or encoding.lower() == "iso-8859-1":
            encoding = resp.apparent_encoding or "utf-8"
        try:
            html_text = raw_bytes.decode(encoding, errors="replace")
        except LookupError:
            html_text = raw_bytes.decode("utf-8", errors="replace")

        doc = extract_document_from_html(
            html=html_text,
            url=url,
            final_url=final_url,
            max_text_chars=max_text_chars,
        )
        doc.status_code = status_code
        doc.content_type = content_type
        return doc
    except Exception as exc:  # noqa: BLE001
        return FetchedDocument(
            url=url,
            final_url=url,
            error=f"{type(exc).__name__}: {exc}",
        )


def _cli() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) < 2:
        print("Usage: python -m scripts.fetch_clean <url>", file=sys.stderr)
        return 2
    result = fetch_and_extract(sys.argv[1])
    print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))
    return 0 if not result.error else 1


if __name__ == "__main__":
    raise SystemExit(_cli())
