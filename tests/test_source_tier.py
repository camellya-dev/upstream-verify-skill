"""Offline unit tests for scripts.source_tier."""

from __future__ import annotations

import pytest

from scripts.source_tier import classify_source, normalize_domain


class TestNormalizeDomain:
    def test_strips_scheme_www_and_port(self):
        assert normalize_domain("https://www.FDA.gov:443/medical-devices") == "fda.gov"
        assert normalize_domain("http://www.pmda.go.jp/english/") == "pmda.go.jp"
        assert normalize_domain("sec.gov/edgar") == "sec.gov"
        assert normalize_domain("") == ""


class TestTier1PrimarySources:
    @pytest.mark.parametrize(
        "url",
        [
            "https://www.pmda.go.jp/english/review-services/reviews/approved-information/devices/0001.html",
            "https://www.fda.gov/medical-devices/510k-clearances",
            "https://www.sec.gov/Archives/edgar/data/320193/000032019325000010/aapl-2025.htm",
            "https://disclosure2.edinet-fsa.go.jp/week0010.aspx",
            "https://www.houjin-bangou.nta.go.jp/henkorireki-johoto.html",
            "https://ustr.gov/issue-areas/enforcement/section-301-investigations",
            "https://eur-lex.europa.eu/eli/reg/2017/745/oj",
            "https://www.nmpa.gov.cn/ylqx/ylqxggtg/index.html",
            "https://find-and-update.company-information.service.gov.uk/company/00000006",
            "https://www.who.int/publications/i/item/9789240012345",
        ],
    )
    def test_regulatory_and_statutory_portals_are_tier_1(self, url):
        res = classify_source(url, preset="regulatory_compliance")
        assert res.tier == 1
        assert res.authority_score >= 0.90
        assert res.category == "government_regulatory"

    def test_peer_reviewed_and_preprint_with_provenance_note(self):
        pubmed = classify_source("https://pubmed.ncbi.nlm.nih.gov/38123456/")
        assert pubmed.tier == 1
        assert pubmed.category == "peer_reviewed"

        arxiv = classify_source("https://arxiv.org/abs/2501.01234")
        assert arxiv.tier == 1
        assert arxiv.category == "preprint"
        assert any("peer-review" in n.lower() for n in arxiv.provenance_notes)

    def test_target_entity_official_domain_promoted_to_tier_1(self):
        res = classify_source(
            "https://www.keyence.co.jp/ir/library/annual-report/",
            target_domains=["keyence.co.jp"],
        )
        assert res.tier == 1
        assert res.category == "official_entity_primary"
        assert res.authority_score >= 0.90

    def test_github_releases_vs_issues(self):
        release = classify_source("https://github.com/org/repo/releases/tag/v2.0.0")
        issue = classify_source("https://github.com/org/repo/issues/421")
        assert release.tier == 1
        assert issue.tier == 3


class TestTier2SecondarySources:
    @pytest.mark.parametrize(
        "url",
        [
            "https://www.reuters.com/business/autos-transportation/example-2026-01-10/",
            "https://asia.nikkei.com/Business/Technology/example",
            "https://www.ft.com/content/12345678-abcd",
            "https://www.caixin.com/2026-02-01/102123456.html",
        ],
    )
    def test_reputable_press_is_tier_2(self, url):
        res = classify_source(url)
        assert res.tier == 2
        assert res.category == "reputable_press"

    def test_statista_and_corporate_registries_include_trace_notes(self):
        stat = classify_source("https://www.statista.com/statistics/12345/market-share/")
        assert stat.tier == 2
        assert any("original primary source" in n.lower() for n in stat.provenance_notes)

        qcc = classify_source("https://www.qichacha.com/firm/12345.html")
        assert qcc.tier == 2
        assert any("official registries" in n.lower() for n in qcc.provenance_notes)


class TestTier3CommunitySources:
    @pytest.mark.parametrize(
        "url",
        [
            "https://www.reddit.com/r/medicaldevices/comments/abc123/real_battery_issue/",
            "https://kakaku.com/item/K0001234567/spec/",
            "https://www.amazon.co.jp/dp/B09XYZ1234",
            "https://en.wikipedia.org/wiki/Pharmaceuticals_and_Medical_Devices_Agency",
        ],
    )
    def test_community_and_wiki_are_tier_3(self, url):
        res = classify_source(url, preset="competitor_channel_intel")
        assert res.tier == 3


class TestTier4LowTrustAndContentFarms:
    @pytest.mark.parametrize(
        "url",
        [
            "https://www.prnewswire.com/news-releases/acme-launches-device-302012345.html",
            "https://prtimes.jp/main/html/rd/p/000000012.000099999.html",
        ],
    )
    def test_pr_wires_are_tier_4(self, url):
        res = classify_source(url)
        assert res.tier == 4
        assert res.category == "pr_wire"

    @pytest.mark.parametrize(
        "url",
        [
            "https://baijiahao.baidu.com/s?id=178912345678",
            "https://www.sohu.com/a/765432100_123456",
            "https://mp.weixin.qq.com/s/AbCdEfGhIjKl",
            "https://zhuanlan.zhihu.com/p/678901234",
            "https://www.maigoo.com/brand/list_1234.html",
            "https://my-best.com/12345",
            "https://www.forbes.com/advisor/business/best-crm-software/",
            "https://www.163.com/dy/article/J1234567890.html",
        ],
    )
    def test_content_farms_and_affiliate_sections_are_tier_4(self, url):
        res = classify_source(url)
        assert res.tier == 4

    def test_unknown_seo_listicle_domain_is_tier_4(self):
        res = classify_source(
            "https://gadget-ranking-pro.example/top-10-best-glucose-monitors-2026",
            title="Top 10 Best Glucose Monitors in 2026 [Updated]",
        )
        assert res.tier == 4
        assert res.category == "suspected_seo_listicle"

    def test_invalid_url_handled_gracefully(self):
        res = classify_source("")
        assert res.tier == 4
        assert res.category == "invalid_url"


class TestRedirectUnwrappingAndCreatorLeads:
    def test_unwraps_zhihu_and_google_redirect_wrappers(self):
        zhihu_wrap = "https://link.zhihu.com/?target=https%3A%2F%2Fwww.pmda.go.jp%2Fenglish%2Freview-services%2Foutline%2F0002.html"
        res_zh = classify_source(zhihu_wrap)
        assert res_zh.tier == 1
        assert res_zh.domain == "pmda.go.jp"

        google_wrap = "https://www.google.com/url?q=https%3A%2F%2Fwww.fda.gov%2Fmedical-devices%2F510k-clearances&sa=U"
        res_g = classify_source(google_wrap)
        assert res_g.tier == 1
        assert res_g.domain == "fda.gov"

    def test_primary_backed_creator_article_promoted_to_tier_3_lead(self):
        res = classify_source(
            "https://zhuanlan.zhihu.com/p/777888999",
            title="日本PMDA第169号省令QMS条款逐条拆解",
            outbound_links=["https://www.pmda.go.jp/english/review-services/qms/0001.html"],
        )
        assert res.tier == 3
        assert res.category == "primary_backed_creator_lead"

    def test_seo_listicle_on_zhihu_stays_tier_4_even_with_primary_link(self):
        res = classify_source(
            "https://zhuanlan.zhihu.com/p/111222333",
            title="2026最新十大品牌排行榜推荐",
            outbound_links=["https://www.fda.gov/"],
        )
        assert res.tier == 4

    def test_target_domain_marketing_blog_downgraded_below_official_ir(self):
        ir_doc = classify_source(
            "https://www.acme-med.example/ir/annual-report-2026.pdf",
            target_domains=["acme-med.example"],
        )
        blog_doc = classify_source(
            "https://www.acme-med.example/blog/why-us-vs-competitors",
            target_domains=["acme-med.example"],
        )
        assert ir_doc.tier == 1
        assert ir_doc.category == "official_entity_primary"
        assert blog_doc.tier == 2
        assert blog_doc.category == "official_entity_marketing"

    def test_bare_europa_and_japanese_prefectural_gov_are_tier_1(self):
        eu_bare = classify_source("https://europa.eu/")
        pref_jp = classify_source("https://www.pref.ibaraki.jp/hokenfukushi/yakumu/")
        metro_lg = classify_source("https://www.metro.tokyo.lg.jp/")
        assert eu_bare.tier == 1
        assert eu_bare.category == "government_regulatory"
        assert pref_jp.tier == 1
        assert pref_jp.category == "government_regulatory"
        assert metro_lg.tier == 1
        assert metro_lg.category == "government_regulatory"


