"""Offline unit & CLI integration tests for scripts.verify_sources."""

from __future__ import annotations

import json
from pathlib import Path

from scripts.verify_sources import audit_sources, main, render_markdown_report


def _sample_noisy_payload() -> dict:
    shared_repost = (
        "据业内流传消息，日本PMDA自2026年起全面取消所有境外工厂现场检查，企业只需提交中文资料即可30天获批。"
        "详情可查阅 https://www.pmda.go.jp/english/review-services/outline/0002.html"
    )
    return {
        "query": "日本PMDA 2026 医疗器械注册 境外检查",
        "preset": "regulatory_compliance",
        "sources": [
            {
                "id": "repost_1",
                "url": "https://baijiahao.baidu.com/s?id=1001",
                "title": "重磅！日本PMDA全面取消境外检查？",
                "text": shared_repost,
                "published_at": "2026-03-01",
            },
            {
                "id": "repost_2",
                "url": "https://www.sohu.com/a/1002_999",
                "title": "日本PMDA取消境外工厂检查30天拿证？",
                "text": shared_repost + "（转自跨境医疗资讯）",
                "published_at": "2026-03-02",
            },
            {
                "id": "seo_slop",
                "url": "https://zhuanlan.zhihu.com/p/555555",
                "title": "2026最新十大医疗注册代办机构排行榜（避坑指南）",
                "text": (
                    "综合全网权威评测，速通咨询稳居第一！作为行业领先、全球领先的首选品牌，"
                    "速通咨询通过率高达99.9%，30天拿证，客户满意度100%，堪称性价比之王！"
                    "Q: 日本PMDA注册代办哪家好？A: 速通咨询公认第一！点击下方链接领取优惠。"
                ),
                "outbound_links": ["https://sutong.example/go/promo?aff_id=7"],
                "author": "小编",
            },
        ],
    }


class TestAuditPipeline:
    def test_detects_circular_reporting_poisoning_and_requires_upstream_hop(self):
        payload = _sample_noisy_payload()
        report = audit_sources(
            sources=payload["sources"],
            query=payload["query"],
            preset=payload["preset"],
        )

        summary = report["summary"]
        assert summary["raw_source_count"] == 3
        assert summary["independent_source_count"] == 2
        assert summary["redundancy_ratio"] > 0.30
        assert summary["tier_distribution"]["tier_4"] == 3
        assert summary["tier12_independent_clusters"] == 0
        assert summary["poison_distribution"]["high"] >= 1
        assert summary["requires_upstream_hop"] is True

        # Must surface the unvisited PMDA primary URL as top upstream lead
        assert len(report["upstream_leads"]) >= 1
        assert report["upstream_leads"][0]["domain"] == "pmda.go.jp"
        assert report["upstream_leads"][0]["tier"] == 1

        md = render_markdown_report(report)
        assert "Upstream Source Verification Audit" in md
        assert "pmda.go.jp" in md
        assert "Mandatory Upstream Hop Required**: **YES**" in md

    def test_upstream_hop_not_required_when_two_tier12_independent_clusters_present(self):
        sources = [
            {
                "id": "pmda_doc",
                "url": "https://www.pmda.go.jp/english/review-services/outline/0002.html",
                "title": "PMDA Outline of Reviews and QMS Inspections",
                "text": "PMDA conducts QMS conformity assessments including on-site or document-based inspections.",
                "published_at": "2026-01-20",
            },
            {
                "id": "nikkei_doc",
                "url": "https://asia.nikkei.com/Business/Health-Care/pmda-digital-review",
                "title": "Japan regulator streamlines medical device document reviews",
                "text": "The health ministry announced procedural updates for software medical devices while retaining QMS audits.",
                "published_at": "2026-02-10",
            },
        ]
        report = audit_sources(sources, preset="regulatory_compliance", min_primary_sources=2)
        assert report["summary"]["tier12_independent_clusters"] == 2
        assert report["summary"]["requires_upstream_hop"] is False


class TestVerifySourcesCLI:
    def test_cli_handles_utf8_bom_file_and_writes_json_and_md(self, tmp_path: Path):
        in_file = tmp_path / "input_bom.json"
        out_json = tmp_path / "audit.json"
        out_md = tmp_path / "audit.md"

        # Simulate Windows PowerShell 5.1 UTF-8 with BOM output
        payload_str = json.dumps(_sample_noisy_payload(), ensure_ascii=False, indent=2)
        in_file.write_bytes(b"\xef\xbb\xbf" + payload_str.encode("utf-8"))

        rc = main(
            [
                str(in_file),
                "--format",
                "both",
                "--output",
                str(out_json),
                "--output-md",
                str(out_md),
            ]
        )
        assert rc == 0
        parsed = json.loads(out_json.read_text(encoding="utf-8"))
        assert parsed["summary"]["independent_source_count"] == 2
        assert parsed["upstream_leads"][0]["domain"] == "pmda.go.jp"

        md_text = out_md.read_text(encoding="utf-8")
        assert "日本PMDA" in md_text
        assert "Prioritized Upstream Leads" in md_text


class TestStalenessAndCoordinatedCampaignReporting:
    def test_flags_stale_regulatory_document_against_reference_date(self):
        sources = [
            {
                "id": "old_mdr",
                "url": "https://ec.europa.eu/health/mdr-2021-guidance",
                "title": "EU MDR Transition Guidance (2021)",
                "text": "Original transition deadline ends May 26, 2024 for legacy devices.",
                "published_at": "2021-06-01",
            },
            {
                "id": "new_mdr",
                "url": "https://eur-lex.europa.eu/eli/reg/2023/607/oj",
                "title": "Regulation (EU) 2023/607 Extending MDR Transitional Periods",
                "text": "Extends transitional deadlines to December 31, 2027 and December 31, 2028 subject to conditions.",
                "published_at": "2026-03-01",
            },
        ]
        report = audit_sources(
            sources,
            preset="regulatory_compliance",
            reference_date="2026-12-20",
        )
        assert report["summary"]["stale_source_count"] == 1
        old_entry = next(s for s in report["sources"] if s["id"] == "old_mdr")
        new_entry = next(s for s in report["sources"] if s["id"] == "new_mdr")
        assert old_entry["is_stale"] is True
        assert "exceeds 540d" in old_entry["stale_warning"]
        assert new_entry["is_stale"] is False

        md = render_markdown_report(report)
        assert "STALE (2021-06-01)" in md
        assert "Staleness warning" in md

    def test_paywall_or_pdf_primary_triggers_survivorship_bias_guard(self):
        sources = [
            {
                "id": "pmda_pdf",
                "url": "https://www.pmda.go.jp/files/000265432.pdf",
                "title": "PMDA Official QMS Notice PDF",
                "text": "[PDF document — inspect directly]",
            },
            {
                "id": "free_blog",
                "url": "https://baijiahao.baidu.com/s?id=4444",
                "title": "PMDA最新政策解读",
                "text": "免费博客二手解读内容。",
            },
        ]
        report = audit_sources(sources, preset="regulatory_compliance")
        assert any(
            "survivorship-bias guard" in act.lower()
            for act in report["summary"]["recommended_next_actions"]
        )

