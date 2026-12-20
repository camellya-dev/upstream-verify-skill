"""Offline unit tests for scripts.fetch_clean HTML extraction."""

from __future__ import annotations

from scripts.fetch_clean import extract_document_from_html


SAMPLE_EN_HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>Ignored Fallback Title</title>
  <meta property="og:title" content="Section 301 Tariff Update on Medical Devices">
  <link rel="canonical" href="https://www.reuters.com/markets/section-301-update">
  <script type="application/ld+json">
  {
    "@context": "https://schema.org",
    "@type": "NewsArticle",
    "datePublished": "2026-05-14T10:30:00Z",
    "author": {"@type": "Person", "name": "Jane Doe"}
  }
  </script>
</head>
<body>
  <header><nav><a href="https://nav-noise.example/home">Navigation Noise</a></nav></header>
  <article>
    <h1>Section 301 Tariff Update on Medical Devices</h1>
    <p>The USTR published the final tariff schedule for medical syringes and PPE.</p>
    <p>See the official notice at
      <a href="https://ustr.gov/section-301/final-notice?utm_source=reuters">USTR Portal</a>
      and internal <a href="/markets/related">related story</a>.
    </p>
    <script>console.log("should be stripped");</script>
  </article>
  <footer><a href="https://footer-noise.example/privacy">Privacy Policy</a></footer>
</body>
</html>
"""

SAMPLE_CJK_HTML = """<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <title>日本PMDA医疗器械审批流程说明</title>
  <meta name="author" content="合规研究组">
</head>
<body>
  <main>
    <div class="meta">发布日期：2026年04月08日</div>
    <p>根据日本独立行政法人医药品医疗器械综合机构（PMDA）的官方指南，海外企业申请认证需指定DMAH。</p>
    <p>官方原文链接：<a href="https://www.pmda.go.jp/english/review-services/outline/0002.html">PMDA 指南</a></p>
    <p><a href="javascript:void(0)">忽略脚本链接</a> <a href="#top">锚点</a></p>
  </main>
</body>
</html>
"""


class TestExtractDocumentFromHtml:
    def test_extracts_json_ld_canonical_main_text_and_filters_noise(self):
        doc = extract_document_from_html(
            SAMPLE_EN_HTML,
            url="https://www.reuters.com/markets/section-301-update?utm_source=x",
        )
        assert doc.title == "Section 301 Tariff Update on Medical Devices"
        assert doc.canonical_url == "https://www.reuters.com/markets/section-301-update"
        assert doc.published_at == "2026-05-14T10:30:00Z"
        assert doc.author == "Jane Doe"
        assert "Navigation Noise" not in doc.text
        assert "should be stripped" not in doc.text
        assert "Privacy Policy" not in doc.text
        assert "final tariff schedule" in doc.text

        # Only external links inside <article> should be extracted (utm_source stripped)
        assert doc.outbound_links == ["https://ustr.gov/section-301/final-notice"]

    def test_extracts_cjk_text_inline_date_and_author(self):
        doc = extract_document_from_html(
            SAMPLE_CJK_HTML,
            url="https://compliance.example.cn/pmda-guide",
        )
        assert doc.title == "日本PMDA医疗器械审批流程说明"
        assert doc.author == "合规研究组"
        assert doc.published_at == "2026-04-08"
        assert "PMDA" in doc.text
        assert doc.outbound_links == ["https://www.pmda.go.jp/english/review-services/outline/0002.html"]

    def test_max_text_chars_truncation(self):
        html = f"<html><body><article><p>{'A' * 500}</p></article></body></html>"
        doc = extract_document_from_html(html, url="https://example.org/long", max_text_chars=100)
        assert len(doc.text) <= 103
        assert doc.text.endswith("...")
