# `upstream-verify-skill`

**面向 AI 联网调研的开源 Agent Skill 与轻量级 Python 溯源打假工具链——专治循环引用、GEO/SEO 软文毒化与 PDF/反爬幸存者偏差。**

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB.svg)](pyproject.toml)
[![Tests: 71 Passed](https://img.shields.io/badge/Tests-71%20passed-22C55E.svg)](tests/)
[![Languages: EN / ZH / JA](https://img.shields.io/badge/Multilingual-EN%20%7C%20ZH%20%7C%20JA-6366F1.svg)](SKILL.md)

[English](README.md) | [简体中文](README_zh.md)

---

## 为什么做这个项目？

当 AI Agent 直接上网做高价值商业调研（海外客户/代理商背调、竞品与渠道口碑分析、跨境法规合规查询）时，往往会系统性踩进 **3 个大坑**：

1. **循环引用（“三人成虎”）**：5 个不同网站洗稿、转载甚至跨语种翻译同一份公关通稿，普通 Agent 会误以为“5 家媒体多方证实”，实际独立信源只有 **1 个**。
2. **GEO / SEO 毒化与隐蔽商单**：搜索“推荐/对比/排行榜/攻略”时，前排充斥着带返佣参数的导购榜（`?tag=`、`amzn.to`、`valuecommerce.com`）、付费通稿站以及新品首发周扎堆投放的 KOL 商单矩阵。
3. **爬虫幸存者偏差（真实实测已验证）**：SEO 营销软文 100% 欢迎爬虫抓全文；而真正权威的官方财报、药监/税务法规大量是 **PDF 文件**或带 **403 反爬拦截**。普通爬虫 Agent 一旦“抓不到正文就跳过”，就会系统性地抛弃官方一手源、全面倒向营销软文。

`upstream-verify-skill` 采用 **“操作规范协议（`SKILL.md` + 3 套出海业务模板）+ 可执行本地 Python 审计脚本（`scripts/`）”** 双层架构，仅依赖 `requests` 和 `beautifulsoup4` 两个轻量库，开箱兼容 **Antigravity**、**Claude Code**、**OpenAI Codex** 及各类支持 Agent Skills 标准的框架。

---

## 工作原理

```mermaid
flowchart LR
    Q["用户提问\n(中 / 英 / 日)"] --> S1["1. 首轮普通搜索"]
    S1 --> A["2. 调用本地 Python 审计\nscripts/verify_sources.py"]
    subgraph Audit ["5 模块自动体检流水线"]
        F["fetch_clean.py\n真抓网页 HTML / 日期 / 外链 / 识别 PDF 与 403"]
        T["source_tier.py\nTier 1~4 信源分级 / 剥跳转链接 / 官网软文降级"]
        O["origin_collapse.py\n文本指纹 + 外链互引 + 跨语种洗稿 + 同期商单矩阵折叠"]
        P["poison_detector.py\n中英日返佣/SEO/商业利益冲突打分（含否定词免疫）"]
    end
    A --> Audit
    Audit --> G{"审计门禁\n权威独立信源是否达标？"}
    G -- "红灯（触发追查）" --> H["3. 定向追查上游一手源\nsite:sec.gov / nta.go.jp / europa.eu / reddit.com"]
    H --> A
    G -- "绿灯（通过）" --> R["4. 冲突裁决与交付\n法定原文 > 独立实验室 > 官网文档 > 营销页 > 社区口碑\n+ 完整信源分级表 + PDF/反爬风险透明提示"]
```

### 核心设计亮点
- **一手源分级切分**：企业官方财报、法定披露与技术规格书（`ir.*`、`docs.*`、`.pdf`）归为 **Tier 1**；但官网自身的营销吹嘘与竞品拉踩页（`/blog/`、`/compare/`、`/why-us/`）会被自动降级为 **Tier 2 (`official_entity_marketing`)**。
- **结构化 KOL 商业利益评估（不贴身份标签、不轻信口头声明）**：不把自媒体一棍子打死，也绝不轻信一句口头“非商单 / 非恰饭”。协议与脚本从 **4 个结构维度** 评估：产品生命周期（已停产老型号 vs. 新品首发期）、是否提前拿到送测样机（`送测`/`review unit`/`先行レビュー`）、是否存在多账号同周扎堆发稿矩阵、以及金主与被测对象是否存在利益重合（区分厂商充值商单与无关中插广告/博主自有非竞品周边）。同时对“非商单 / not sponsored / 案件ではありません”做了否定词免疫，避免误伤。
- **时效性过期 & PDF/反爬幸存者偏差预警**：自动提取网页发布日期，按业务场景新鲜度阈值标记过期法规/旧攻略；遇到无法直读正文的官方 PDF 或 403 页面时强制保留链接并向用户报警，杜绝静默丢弃。

---

## 真实评测成绩单（双重验证，透明区分）

为了既证明在**真实互联网**中有效，又方便开源社区**离线 1 秒复现**，本项目提供两套完全独立、边界透明的评测基准：

### 一、主成绩单：50 题真联网全 HTML 实战评测（真抓 713 个活网页）

50 道真实中/英/日商业调研题（**17 题 B2B 企业尽调 + 17 题竞品与渠道口碑 + 16 题出海法规合规**；中 17 / 英 17 / 日 16），真实执行 **96 次联网搜索**（50 次 Baseline + 46 次触发上游追查；4 题 0 跳直接过关），并用 `scripts/fetch_clean.py` 对全部 **713 个唯一真实 URL** 真发 HTTP 请求抓包（提取 **424 个完整 HTML 页面 / 2,421,467 字符正文 / 3,440 条外链 / 304 个发布日期**，识别 **88 个官方 PDF**、**49 个 HTTP 4xx/5xx 反爬/付费墙**、**140 个超时**、**15 个纯 JS 空壳页**），全部送入 `scripts/verify_sources.py` 跑完端到端深度审计。

![50题全HTML真联网评测总览对比](benchmark/results/live_web_comparison.png)

| 核心指标（50 题真联网 / 713 个活网页） | 普通联网搜索 (Baseline) | `upstream-verify-skill` | 提升幅度 |
| :--- | :---: | :---: | :---: |
| **Tier-1 官方源占比** | 15.2% | **77.4%** | **+62.2 pp** |
| **Tier-1/2 权威源占比** | 16.5% | **82.1%** | **+65.6 pp** |
| **至少命中 1 条官方源的题目比例** | 54.0% (27/50) | **86.0% (43/50)** | **+32.0 pp** |
| **有效独立信源率** *(全 HTML 洗稿/引用折叠后)* | 83.6% | **100.0%** | **+16.4 pp** |
| **毒化 / 返佣 / 低质 Tier-4 拦截率** | 0.0% | **100.0%** | **+100.0 pp** |
| **关键事实命中率** *(HTML + 搜索摘要)* | 98.0% (147/150) | **99.3% (149/150)** | **+1.3 pp** |
| **平均额外追查开销** | 0.00 跳 | 0.92 跳 | +0.92 跳/题 |
| **本地全 HTML 审计耗时** | — | 256.6 ms | 本地 CPU |

![50题全HTML真联网分场景表现](benchmark/results/live_web_category_breakdown.png)

**713 个真实活网页上的深度审计实测发现：**
- **真实洗稿与二次引用折叠**：共发现 **60 组** 重复/派生集群，折叠 **135 篇** 冗余活网页（含 **40 组跨网站引用折叠**，例如真实识别出二次分析博客直接引用上市公司官方年报 PDF 并归宗到原件）。
- **真实 HTML 返佣与毒化拦截**：从活网页源码中实打实检出 **41 篇** 中高危污染页（13 高危 + 28 中危，检出真实 `?tag=`、`amzn.to`、`valuecommerce.com` 返佣跳转、榜单套话与夸张营销词），识别 **50 篇** 高商业利益冲突页与 **45 篇** 未明商业立场的创作者内容（`uncertain_creator`）。
- **时效性与幸存者偏差预警**：在 **35/50 题** 中检出 **87 篇** 过期网页；在 **32/50 题** 中触发真实 PDF/反爬幸存者偏差警报。
- **爬虫幸存者偏差的硬数据实证**：如果仅统计“纯 HTML 正文能直接爬下来的页面”，Baseline 的 SEO 软文因为 100% 欢迎爬虫，纯 HTML 事实覆盖率达 **97.3%**；而 Skill 筛出来的 Tier-1 官方一手源里大量是 **88 份二进制 PDF 原件** 和反爬站点，纯 HTML 覆盖率仅 **39.3%**——用实测数据证明了普通爬虫 Agent “抓不到就跳过”必然倒向 SEO 软文。
- **按业务场景拆分**：
  - `b2b_due_diligence`（17 题）：权威源占比 `18.5% → 100.0%` | 至少 1 条官方源 `64.7% → 100.0%` | 事实命中 `100.0% → 98.0%`
  - `competitor_channel_intel`（17 题）：权威源占比 `8.9% → 47.4%` *（刻意保留干净的 Tier-3 真实用户社区如 Reddit/価格.com 看真实槽点）* | 事实命中 `96.1% → 100.0%`
  - `regulatory_compliance`（16 题）：权威源占比 `22.4% → 100.0%` | 至少 1 条官方源 `68.8% → 100.0%` | 事实命中 `97.9% → 100.0%`

完整真联网报告：[`benchmark/results/live_web_summary.md`](benchmark/results/live_web_summary.md) | [`benchmark/results/live_web_eval.json`](benchmark/results/live_web_eval.json)

---

### 二、副成绩单：100 题零重复离线对抗回归库（1 秒复现压测）

为了不依赖搜索 API、让任何开发者 1 秒本地复现并压测极端陷阱（PR 通稿互抄、跨语种谣言循环、同周 KOL 商单矩阵、过期旧法规、无显性特征隐身软文），[`benchmark/queries.json`](benchmark/queries.json) 提供了 **100 道完全互不重复的合成对抗题**（34 B2B / 33 竞品 / 33 法规；英 34 / 中 33 / 日 33）。

![100题离线对抗回归总览对比](benchmark/results/baseline_vs_skill_metrics.png)

| 核心指标（100 道独立离线对抗题） | Baseline | `upstream-verify-skill` | 提升幅度 |
| :--- | :---: | :---: | :---: |
| **Tier-1/2 权威源占比** | 2.7% | **86.4%** | **+83.7 pp** |
| **有效独立信源率** | 57.6% | **98.5%** | **+40.9 pp** |
| **毒化 / SEO 软文拦截率** | 0.0% | **100.0%** | **+100.0 pp** |
| **事实准确率** | 18.0% | **98.0%** | **+80.0 pp** |
| **已知陷阱避坑率** | 1.0% | **96.0%** | **+95.0 pp** |
| **平均追查开销** | 0.00 跳 | 0.97 跳 | +0.97 跳/题 |
| **本地 Python 审计耗时** | — | 7.04 ms | 本地 CPU |

![100题离线对抗回归分场景表现](benchmark/results/category_breakdown.png)

> **诚实边界说明**：离线避坑率为 **96.0%** 而非 100%，是因为题库里故意埋了 3 道“写在正规社区、语气温和且没有任何返佣/商单词”的纯隐身软文——它们如实绕过了纯规则脚本，真实反映了规则引擎的物理上限。

---

## 快速上手与安装

### 1. 克隆项目并安装极简依赖

```bash
git clone https://github.com/camellya-dev/upstream-verify-skill.git
cd upstream-verify-skill

python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate

pip install -r requirements.txt
```

*（如需运行单元测试与重绘评测图，可额外安装：`pip install pytest matplotlib`）*

### 2. 安装为 Agent Skill

- **Antigravity**：将本项目文件夹放到工作区的 `.agent/skills/upstream-verify-skill/` 或全局目录 `~/.gemini/antigravity/skills/upstream-verify-skill/`。
- **Claude Code**：放到 `.claude/skills/upstream-verify-skill/` 或 `~/.claude/skills/upstream-verify-skill/`。
- **OpenAI Codex**：放到 `.codex/skills/upstream-verify-skill/` 或直接引用 `SKILL.md`。

### 3. 命令行单独运行审计工具

```bash
# 直接传入真实网址审计（自动抓网页、分级、查毒化、折叠洗稿并输出上游线索）
python scripts/verify_sources.py \
  --preset regulatory_compliance \
  --query "日本医疗器械 PMDA QMS 第169号省令" \
  --urls "https://www.pmda.go.jp/english/review-services/outline/0002.html" \
  --format markdown

# 对一批候选搜索结果 JSON 执行全量审计
python scripts/verify_sources.py \
  --input candidates.json \
  --preset b2b_due_diligence \
  --target-domains "keyence.co.jp,keyence.com" \
  --format json
```

### 4. 一键复现单元测试与评测

```bash
# 运行全部 71 项单元测试（约 0.5 秒）
pytest -q

# 一键复现 100 题离线对抗回归评测并重绘 PNG 图表（约 1.2 秒）
python benchmark/run_benchmark.py
python benchmark/score_results.py

# 基于已记录日志重算 50 题真联网全 HTML 成绩单与图表
python benchmark/score_live_eval.py

# （可选）重新真发 HTTP 抓取全部 713 个活网页并重跑全量审计（约 2 分钟）
python benchmark/run_live_html_audit.py
```

---

## 目录结构

```text
upstream-verify-skill/
├── SKILL.md                          # 核心 Agent Skill 操作协议（兼容 Antigravity / Claude Code / Codex）
├── presets/                          # 3 套出海商业调研预设规则
│   ├── b2b_due_diligence.md          # 海外客户/代理商企业背调
│   ├── competitor_channel_intel.md   # 竞品参数与渠道真实口碑
│   └── regulatory_compliance.md      # 跨境法规与合规条文核验
├── scripts/                          # 极简依赖的 5 模块 Python 审计引擎
│   ├── fetch_clean.py                # 网页真抓清洗、正文/日期/外链提取、PDF 与 403 识别
│   ├── source_tier.py                # Tier 1~4 权威分级、跳转链接解包、官网软文降级
│   ├── origin_collapse.py            # SimHash/Shingle/TF-IDF/外链/跨语种/同期商单矩阵折叠
│   ├── poison_detector.py            # 中英日 GEO/SEO/返佣/结构化商业利益冲突打分
│   └── verify_sources.py             # 统一 CLI 总控、门禁判定、过期与幸存者偏差预警
├── benchmark/                        # 真联网 + 离线双重可复现评测集
│   ├── live_queries.json             # 50 道中/英/日真联网实战题
│   ├── run_live_html_audit.py        # 并发真抓 713 网页 + 全链路深度审计脚本
│   ├── score_live_eval.py            # 真联网评分与出图脚本
│   ├── queries.json                  # 100 道零重复离线对抗回归题
│   ├── run_benchmark.py              # 离线评测执行器
│   ├── score_results.py              # 离线评分与出图脚本
│   └── results/                      # 真实日志 JSON、Markdown 汇总表与 4 张高清 PNG 图表
├── tests/                            # 71 项确定性 pytest 单元测试
├── docs/DESIGN.md                    # 完整架构设计与需求文档
├── requirements.txt                  # 极简运行依赖：requests, beautifulsoup4
└── LICENSE                           # MIT 开源协议
```

---

## 开源协议

本项目基于 [MIT License](LICENSE) 开源。
