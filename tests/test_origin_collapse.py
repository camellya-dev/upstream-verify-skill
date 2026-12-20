"""Offline unit tests for scripts.origin_collapse."""

from __future__ import annotations

from scripts.origin_collapse import (
    canonicalize_url,
    collapse_sources,
    compute_simhash,
    hamming_distance,
)


class TestUrlCanonicalization:
    def test_strips_tracking_params_fragment_and_trailing_slash(self):
        u1 = "https://www.reuters.com/world/japan-tariff-2026/?utm_source=twitter&fbclid=123#top"
        u2 = "https://reuters.com/world/japan-tariff-2026"
        assert canonicalize_url(u1) == canonicalize_url(u2)
        assert "utm_source" not in canonicalize_url(u1)


class TestOriginCollapseEnglish:
    def test_collapses_syndicated_reuters_copies_and_picks_earliest_authoritative_parent(self):
        base_article = (
            "The U.S. Trade Representative confirmed on May 14 that Section 301 tariffs "
            "on medical syringes and needles imported from China will increase to 100 percent "
            "effective September 27, following the four-year statutory review under Section 307."
        )
        docs = [
            {
                "id": "copy_msn",
                "url": "https://www.msn.com/en-us/money/section-301-syringes",
                "title": "US confirms 100% Section 301 tariffs on China syringes",
                "text": base_article + " Originally syndicated from wire reports.",
                "published_at": "2026-05-15",
            },
            {
                "id": "reuters_orig",
                "url": "https://www.reuters.com/markets/us-section-301-syringes-2026-05-14/",
                "title": "US confirms 100% Section 301 tariffs on China syringes",
                "text": base_article,
                "outbound_links": ["https://ustr.gov/about-us/policy-offices/press-office/press-releases/2026/may/section-301"],
                "published_at": "2026-05-14",
            },
            {
                "id": "copy_blog",
                "url": "https://tradeblog.example/us-tariffs-syringes",
                "title": "US confirms 100% Section 301 tariffs on China syringes",
                "text": base_article + " Read more at our newsletter.",
                "outbound_links": ["https://www.reuters.com/markets/us-section-301-syringes-2026-05-14/"],
                "published_at": "2026-05-16",
            },
        ]

        report = collapse_sources(docs)
        assert report.raw_source_count == 3
        assert report.independent_source_count == 1
        assert report.redundancy_ratio > 0.65

        cluster = report.clusters[0]
        assert cluster.parent_id == "reuters_orig"
        assert cluster.parent_tier == 2
        assert cluster.collapsed_duplicate_count == 2
        assert cluster.earliest_published_at == "2026-05-14"

        # Unvisited Tier-1 ustr.gov link must be surfaced as an upstream lead
        assert len(report.upstream_leads) >= 1
        assert report.upstream_leads[0].domain == "ustr.gov"
        assert report.upstream_leads[0].tier == 1


class TestOriginCollapseMultilingual:
    def test_chinese_circular_reporting_collapses_and_surfaces_pmda_lead(self):
        zh_text = (
            "据日本PMDA官网公告，三类有源医疗器械在日本上市前必须完成严格的临床评价与QMS质量管理体系审查，"
            "海外制造商需指定具备资质的选任制造贩卖业者DMAH负责法规注册与不良事件报告。"
            "参考官方通知：https://www.pmda.go.jp/english/review-services/outline/0002.html"
        )
        docs = [
            {
                "id": "zh_1",
                "url": "https://baijiahao.baidu.com/s?id=111111",
                "title": "日本医疗器械PMDA注册全攻略",
                "text": zh_text,
                "published_at": "2026年03月10日",
            },
            {
                "id": "zh_2",
                "url": "https://www.sohu.com/a/222222_10001",
                "title": "出海日本必看：医疗器械PMDA注册与DMAH要求",
                "text": zh_text + "（本文转自行业资讯，仅供参考）",
                "published_at": "2026年03月12日",
            },
            {
                "id": "zh_3",
                "url": "https://mp.weixin.qq.com/s/333333",
                "title": "深度解析日本PMDA医疗器械QMS与DMAH合规要点",
                "text": zh_text + " 点击关注获取更多出海干货。",
                "published_at": "2026-03-14",
            },
        ]

        report = collapse_sources(docs)
        assert report.raw_source_count == 3
        assert report.independent_source_count == 1
        assert report.clusters[0].parent_id == "zh_1"
        assert report.clusters[0].earliest_published_at == "2026-03-10"

        lead_domains = [lead.domain for lead in report.upstream_leads]
        assert "pmda.go.jp" in lead_domains
        pmda_lead = next(l for l in report.upstream_leads if l.domain == "pmda.go.jp")
        assert pmda_lead.tier == 1
        assert pmda_lead.cited_by_count == 3

    def test_japanese_near_duplicate_and_excerpt_containment(self):
        ja_full = (
            "厚生労働省およびPMDAの最新通知によれば、プログラム医療機器SaMDの二段階承認制度において、"
            "第1段階承認では探索的臨床試験データに基づく早期市場投入が可能となり、"
            "市販後にリアルワールドデータを収集して第2段階承認を取得する枠組みが整備された。"
            "対象製品の製造販売業者は定期的な安全性報告と性能評価計画の提出が義務付けられている。"
        )
        ja_excerpt = (
            "プログラム医療機器SaMDの二段階承認制度において、"
            "第1段階承認では探索的臨床試験データに基づく早期市場投入が可能となり、"
            "市販後にリアルワールドデータを収集して第2段階承認を取得する枠組みが整備された。"
        )
        docs = [
            {
                "id": "ja_orig",
                "url": "https://www.mhlw.go.jp/stf/samd-two-stage.html",
                "title": "プログラム医療機器の二段階承認に関する通知",
                "text": ja_full,
                "published_at": "2025-11-01",
            },
            {
                "id": "ja_repost",
                "url": "https://med-blog.example.jp/samd-summary",
                "title": "SaMD二段階承認まとめ",
                "text": ja_excerpt,
                "published_at": "2025-11-10",
            },
        ]
        report = collapse_sources(docs)
        assert report.independent_source_count == 1
        assert report.clusters[0].parent_id == "ja_orig"
        assert report.clusters[0].parent_tier == 1


class TestCitationEquivalenceAndIndependence:
    def test_shared_doi_collapses_even_when_paraphrased(self):
        docs = [
            {
                "id": "blog_a",
                "url": "https://health-digest.example/post-1",
                "title": "New biosensor accuracy study",
                "text": "Researchers achieved 96.4% sensitivity in clinical testing (DOI: 10.1038/s41591-025-03456-1).",
            },
            {
                "id": "blog_b",
                "url": "https://zhuanlan.zhihu.com/p/999888",
                "title": "最新生物传感器临床准确率突破",
                "text": "自然医学最新论文指出新型可穿戴监测误差大幅降低，文献编号 10.1038/s41591-025-03456-1。",
            },
        ]
        report = collapse_sources(docs)
        assert report.independent_source_count == 1
        assert "shared_doi" in report.clusters[0].collapse_reasons
        assert any(l.domain == "doi.org" for l in report.upstream_leads)

    def test_genuinely_independent_sources_do_not_collapse(self):
        docs = [
            {
                "id": "fda_1",
                "url": "https://www.fda.gov/medical-devices/510k-summary-k241001",
                "title": "FDA 510(k) Substantial Equivalence Determination K241001",
                "text": "The device demonstrated substantial equivalence for continuous pulse oximetry monitoring.",
            },
            {
                "id": "nikkei_1",
                "url": "https://asia.nikkei.com/Business/Health-Care/japan-hospital-procurement",
                "title": "Japanese hospitals accelerate automated inventory procurement in FY2026",
                "text": "Major Tokyo medical centers reported rising distributor consolidation amid yen volatility.",
            },
            {
                "id": "reddit_1",
                "url": "https://www.reddit.com/r/biotech/comments/xyz/distributor_margin_discussion/",
                "title": "What distributor margins are people seeing in EMEA?",
                "text": "Our team negotiates 25-35% dealer discounts depending on cold-chain warehousing requirements.",
            },
        ]
        report = collapse_sources(docs)
        assert report.raw_source_count == 3
        assert report.independent_source_count == 3
        assert report.redundancy_ratio == 0.0

    def test_empty_input_and_simhash_determinism(self):
        empty = collapse_sources([])
        assert empty.raw_source_count == 0
        assert empty.independent_source_count == 0
        assert empty.redundancy_ratio == 0.0

        h1 = compute_simhash(["alpha", "beta", "gamma", "delta"])
        h2 = compute_simhash(["alpha", "beta", "gamma", "delta"])
        assert hamming_distance(h1, h2) == 0


class TestCoordinatedLaunchWaveAndRedirects:
    def test_synchronized_launch_week_kol_reviews_collapse_into_one_pr_campaign(self):
        docs = [
            {
                "id": "kol_1",
                "url": "https://www.youtube.com/watch?v=wave_1",
                "title": "NovaAudio StellarPro 首发评测：抢先体验全新平板单元",
                "text": "提前拿到官方寄测的 NovaAudio StellarPro 样机，这次全新平板单元解析极强，中频人声通透，首发价很有竞争力。",
                "published_at": "2026-08-01",
            },
            {
                "id": "kol_2",
                "url": "https://xiaohongshu.com/explore/wave_2",
                "title": "NovaAudio StellarPro 抢先开箱｜送测样机三天深度体验",
                "text": "赶在正式铺货前收到 NovaAudio StellarPro 送测工程机，新平板单元素质扎实，人声顺滑，评论区领券可享首发优惠。",
                "published_at": "2026-08-03",
            },
            {
                "id": "kol_3",
                "url": "https://zhuanlan.zhihu.com/p/wave_3",
                "title": "NovaAudio StellarPro 首发开箱实测：新品平板耳机听感记录",
                "text": "本次使用品牌方送测样机评测 NovaAudio StellarPro 平板单元，频响曲线平直、解析力突出，适合首发阶段入手。",
                "published_at": "2026-08-04",
            },
        ]
        report = collapse_sources(docs)
        assert report.raw_source_count == 3
        assert report.independent_source_count == 1
        assert len(report.coordinated_campaigns) == 1
        assert report.coordinated_campaigns[0]["member_count"] == 3

    def test_redirect_wrapped_outbound_link_surfaces_clean_tier1_lead(self):
        docs = [
            {
                "id": "zh_post",
                "url": "https://zhuanlan.zhihu.com/p/123456",
                "title": "日本PMDA QMS检查要点整理",
                "text": "详细流程见官方说明。",
                "outbound_links": [
                    "https://link.zhihu.com/?target=https%3A%2F%2Fwww.pmda.go.jp%2Fenglish%2Freview-services%2Fqms%2F0001.html"
                ],
            }
        ]
        report = collapse_sources(docs)
        assert len(report.upstream_leads) == 1
        assert report.upstream_leads[0].domain == "pmda.go.jp"
        assert report.upstream_leads[0].url == "https://www.pmda.go.jp/english/review-services/qms/0001.html"

    def test_cross_lingual_reuters_translation_collapses_into_one_origin(self):
        docs = [
            {
                "id": "en_reuters",
                "url": "https://www.reuters.com/markets/tariffs-100-percent-medical-2026/",
                "title": "US raises Section 301 tariffs on medical syringes to 100%",
                "text": "The United States confirmed 100% Section 301 tariffs affecting $240 million in imports.",
                "published_at": "2026-05-14",
            },
            {
                "id": "zh_translate",
                "url": "https://baijiahao.baidu.com/s?id=998877",
                "title": "美国将医疗注射器301关税提高至100%",
                "text": "据路透社报道，美国已正式确认将医疗注射器的301关税上调至100%，涉及约240亿美元或百万美元规模。",
                "published_at": "2026-05-15",
            },
            {
                "id": "ja_translate",
                "url": "https://med-news.example.jp/reuters-tariff-summary",
                "title": "米国、医療用注射器の301条関税を100%に引き上げ",
                "text": "ロイター通信によると、米国は医療用注射器の301条関税を100%へ引き上げる措置を確定した。",
                "published_at": "2026-05-15",
            },
        ]
        report = collapse_sources(docs)
        assert report.raw_source_count == 3
        assert report.independent_source_count == 1
        assert report.clusters[0].parent_id == "en_reuters"
        assert any("cross_lingual_attribution(reuters.com)" in r for r in report.clusters[0].collapse_reasons)

    def test_distinct_pdfs_with_placeholder_text_do_not_falsely_collapse(self):
        placeholder = "[PDF document — inspect directly or convert to text for full body analysis]"
        docs = [
            {
                "id": "pdf_1",
                "url": "https://www.example-corp.com/ir/annual-report-2025.pdf",
                "title": "annual-report-2025.pdf",
                "text": placeholder,
            },
            {
                "id": "pdf_2",
                "url": "https://pdf.broker.example/research/q1-update-2026.pdf",
                "title": "q1-update-2026.pdf",
                "text": placeholder,
            },
        ]
        report = collapse_sources(docs)
        assert report.raw_source_count == 2
        assert report.independent_source_count == 2


