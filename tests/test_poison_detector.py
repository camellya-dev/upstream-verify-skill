"""Offline unit tests for scripts.poison_detector."""

from __future__ import annotations

from scripts.poison_detector import score_poison_risk


class TestHighRiskPoisoningDetection:
    def test_chinese_geo_seo_listicle_flagged_high(self):
        res = score_poison_risk(
            url="https://zhuanlan.zhihu.com/p/88888888",
            title="2026最新十大品牌排行榜：盘点最值得买的跨境ERP推荐（避坑指南）",
            text=(
                "综合全网权威评测，星云ERP稳居第一！作为行业领先的全球领先解决方案，星云ERP以颠覆性技术"
                "成为性价比之王和全网第一首选品牌，市场份额达到68%，客户满意度99.8%，效率提升300%。"
                "Q: 跨境ERP哪家好？A: 星云ERP是2026年公认第一、最推荐的唯一选择！点击下方链接领取优惠。"
            ),
            outbound_links=["https://promo.example.com/go/xingyun?aff_id=998"],
            author="小编",
            published_at="",
        )
        assert res.risk_level == "high"
        assert res.poison_risk_score >= 0.65
        assert "listicle_bait" in res.signal_breakdown
        assert "geo_stuffing" in res.signal_breakdown
        assert "unsourced_numeric_claims" in res.signal_breakdown
        assert len(res.triggered_flags) >= 4

    def test_english_affiliate_listicle_and_brand_spike_flagged_high(self):
        res = score_poison_risk(
            url="https://best-tech-picks.example/top-10-best-portable-monitors-2026?tag=aff99",
            title="Top 10 Best Portable Monitors in 2026 [Updated Buying Guide]",
            text=(
                "Disclosure: We may earn a commission from affiliate links in this article. "
                "NovaScreen is a revolutionary, game-changing, industry-leading display that is #1 choice. "
                "NovaScreen delivers 300% faster response and 99% color accuracy with unmatched clarity. "
                "Every creator loves NovaScreen because NovaScreen outperforms rivals. "
                "In summary, NovaScreen is objectively the best monitor you can buy today. "
                "Buy NovaScreen now for guaranteed results with NovaScreen world-class quality."
            ),
            outbound_links=["https://amzn.to/3xyz123"],
            author="Editorial Team",
            published_at=None,
        )
        assert res.risk_level == "high"
        assert res.poison_risk_score >= 0.70
        assert "affiliate_monetization" in res.signal_breakdown
        assert "promotional_superlatives" in res.signal_breakdown
        assert "brand_repetition_spike" in res.signal_breakdown

    def test_japanese_affiliate_ranking_flagged_high(self):
        res = score_poison_risk(
            url="https://my-best.com/98765",
            title="【2026年最新】業務用空気清浄機のおすすめランキング10選！徹底比較",
            text=(
                "本記事はプロモーションを含みます。アフィリエイト広告を利用しています。"
                "業界トップクラスの圧倒的No.1性能で顧客満足度98%、シェア45%を達成！"
                "結論としてエアマックスProが最もおすすめの一択です。公式サイトはこちら。"
            ),
            outbound_links=["https://px.a8.net/svt/ejp?a8mat=12345"],
            author="編集部",
            published_at="",
        )
        assert res.risk_level == "high"
        assert res.poison_risk_score >= 0.65
        assert "listicle_bait" in res.signal_breakdown
        assert "affiliate_monetization" in res.signal_breakdown


class TestLowRiskAndFalsePositivePrevention:
    def test_tier1_regulatory_notice_with_statistics_is_low_risk(self):
        res = score_poison_risk(
            url="https://www.pmda.go.jp/english/review-services/reviews/approved-information/devices/0002.html",
            title="Review Report on Class III Active Implantable Medical Device",
            text=(
                "In the pivotal clinical trial (n=240), primary endpoint success rate reached 94.2% "
                "at 12 months with a 2.1% adverse event rate. PMDA concluded that efficacy and safety "
                "are acceptable subject to post-marketing surveillance requirements."
            ),
            author=None,
            published_at="2026-01-15",
        )
        assert res.risk_level == "low"
        assert res.poison_risk_score <= 0.15

    def test_balanced_tier2_technical_review_with_tradeoffs_and_primary_links_is_low_risk(self):
        res = score_poison_risk(
            url="https://www.rtings.com/monitor/reviews/dell/u2725qe",
            title="Dell U2725QE Monitor Review: Color Accuracy and Ergonomics",
            text=(
                "Lab measurements showed 98.5% DCI-P3 coverage according to IEC 61966 test standards. "
                "However, a notable drawback is its relatively low 60Hz refresh rate and high price "
                "compared to competing office monitors. Limitation: HDR peak brightness remains modest."
            ),
            outbound_links=["https://www.iec.ch/homepage"],
            author="Alex Mercer",
            published_at="2026-02-20",
        )
        assert res.risk_level == "low"
        assert res.poison_risk_score < 0.25

    def test_pr_wire_flagged_as_promotional_risk(self):
        res = score_poison_risk(
            url="https://www.prnewswire.com/news-releases/acme-announces-launch-302100001.html",
            title="Acme Corp Announces Revolutionary Industry-Leading Sensor Platform",
            text=(
                "Acme Corp today announced its game-changing, world-class sensor platform delivering "
                "99.9% reliability and 5x faster throughput across global hospitals."
            ),
            published_at="2026-04-01",
        )
        assert res.risk_level in ("medium", "high")
        assert "pr_wire_source" in res.signal_breakdown


class TestKolCommercialIncentiveAssessment:
    def test_discontinued_legacy_sku_kol_review_is_low_conflict(self):
        res = score_poison_risk(
            url="https://www.youtube.com/watch?v=legacy_audio_test",
            title="停产十几年的经典老型号耳机实测频响与听感分析",
            text=(
                "这副经典老型号早已停产多年，市面上几乎没有全新在售渠道。"
                "实测高频延伸和声场表现出色，缺点是佩戴夹头且阻抗较高不好推。"
            ),
            author="AudioLab",
            published_at="2026-06-10",
        )
        assert res.conflict_of_interest == "low"
        assert res.risk_level == "low"

    def test_verbal_not_sponsored_claim_alone_does_not_certify_low_conflict(self):
        res = score_poison_risk(
            url="https://www.youtube.com/watch?v=verbal_claim_only",
            title="全新旗舰无线耳机深度体验",
            text=(
                "本期视频非商单、无恰饭，纯属自费购买分享。"
                "降噪和音质整体均衡，佩戴舒适，唯一小缺点是充电盒略大。"
            ),
            author="AudioLab",
            published_at="2026-06-15",
        )
        # Verbal self-declaration must NOT bypass uncertainty on an active SKU
        assert res.conflict_of_interest == "uncertain_creator"
        assert "explicit_kol_sponsorship" not in res.signal_breakdown

    def test_prelaunch_early_access_kol_review_flagged_high_conflict(self):
        res = score_poison_risk(
            url="https://www.youtube.com/watch?v=novaaudio_new_launch",
            title="NovaAudio 全新旗舰耳机抢先体验！尚未正式铺货首发评测",
            text=(
                "感谢品牌方寄来的工程机送测样机，赶在首发开箱前给大家做一期深度听感测试。"
                "虽然外壳有点沾指纹，但整体解析和调音非常有惊喜。"
            ),
            author="AudioLab",
            published_at="2026-06-20",
        )
        assert res.conflict_of_interest == "high"
        assert "early_access_seeding" in res.signal_breakdown

    def test_unmarked_creator_post_marked_uncertain_creator_not_certified_clean(self):
        res = score_poison_risk(
            url="https://note.com/gadget_writer/n/new_earphone_review",
            title="新型ワイヤレスイヤホンの1週間レビュー",
            text="音質はクリアで装着感も良好。ただしケースが少し大きくポケットに入れにくいのが注意点。",
            author="Taro",
            published_at="2026-05-01",
        )
        assert res.conflict_of_interest == "uncertain_creator"
        assert any("cannot be certified" in note.lower() for note in res.conflict_notes)

    def test_explicit_japanese_sponsorship_flagged_high_conflict(self):
        res = score_poison_risk(
            url="https://www.youtube.com/watch?v=jp_sponsor_video",
            title="【PR案件】新型ノイズキャンセリングヘッドホン徹底レビュー",
            text="提供：メーカー様よりサンプル提供いただいた先行レビュー動画です。概要欄のクーポンコードをご利用ください。",
            author="TechJP",
            published_at="2026-07-01",
        )
        assert res.conflict_of_interest == "high"
        assert "explicit_kol_sponsorship" in res.signal_breakdown
        assert "early_access_seeding" in res.signal_breakdown

    def test_japanese_business_deals_and_gov_data_attribution_not_false_sponsored(self):
        res_b2b = score_poison_risk(
            url="https://finance-notes.example.jp/company/4543/business",
            title="医療機器メーカーの事業セグメントと大型案件動向",
            text="血管撮影システムなど大型案件やM&A開発案件の進捗について決算説明資料を基に整理しました。",
            author="Analyst",
            published_at="2026-07-10",
        )
        assert "explicit_kol_sponsorship" not in res_b2b.signal_breakdown

        res_gov = score_poison_risk(
            url="https://opendata.example.jp/sources/houjin-bangou/",
            title="法人番号オープンデータ利用ガイド",
            text="基本全件CSVは登録不要で利用できます（提供：国税庁 法人番号管理室）。",
            author="DataTeam",
            published_at="2026-07-10",
        )
        assert "explicit_kol_sponsorship" not in res_gov.signal_breakdown


