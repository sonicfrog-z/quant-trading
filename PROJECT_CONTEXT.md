# 项目背景与证据索引

审核基准日为 2026-11-20。此包供 Codex 在新的 Git 仓库接续研究使用。七份 Markdown 是整理稿，两份 Python 是 Catalyst300 的已有版本元数据。审核通过后可按包内相对路径放入仓库。本包可以用于读档与规划；运行 Catalyst300 仍需取回相应版本的完整源码和数据。

## 项目目标与当前决策

| 项目 | 已有决定或记录 |
|---|---|
| 研究对象 | 美国市场中低频策略，可用杠杆 ETF。优先覆盖较长历史，包括 2008 熊市；将真实可交易区间与上市前代理区间分列。 |
| 比较标准 | 同起止、同频的含息 QQQ 买入持有。项目筛选目标为费后 CAGR >20%、日度最大回撤幅度 <30%，且同窗跑赢 QQQ。三项属于研究门槛。 |
| 工具分工 | Mia 的 QC 回测、日志和 Object Store 是历史证据来源。Codex 负责代码与证据审阅、独立指标复算和 Git 文档。执行时点及模型需在 LEAN 与未来的 Alpaca 之间单独验证。 |
| 当前重点 | Catalyst300 Phase 2A-FINAL 的月度历史参考复现已获历史签核。先使冻结结果在新仓库可追溯、可恢复，再进入 Phase 2B 稳健性研究。 |
| 其他路线 | 动态杠杆未达到同期 QQQ 收益；QLD/SHY 提高了部分窗口的收益，同时承受较深回撤；FinLab 2× 的短期复现结果在延长样本后明显减弱。具体窗口与来源见策略目录。 |

## 证据如何查找

下表的编号在各文档中通用。“文件核对”表示本次读取了所列文件。“历史报告”表示项目对话或报告曾给出该结果，尚未在本次迁移中重跑。研究推断与建议另行标出。

| 编号 | 原始记录与定位 | 可用于核实 |
|---|---|---|
| V1 | [Catalyst300 CATALOG.py](strategies/catalyst300/versions/CATALOG.py) 与 [Catalyst300 v1.0.0 VERSION.py](strategies/catalyst300/versions/v1_0_0/VERSION.py) | 文件核对。v1.0.0 目录设计、八项清单、原始签核与恢复验收 ID、参数及精确数值。 |
| C1 | 项目文件 `Pasted markdown (2).md`，标题开头为 CATALYST 300 — PHASE 1 IMPLEMENTATION；`Pasted markdown(1).md` 为 PHASE 1B REPORT | 文件核对。QC 项目 ID 39591404、规则、旧 v9、修正分支、订单与指标管线。相似文件名以标题辨别。 |
| C2 | 对话《研究Catalyst 300策略依赖》，2026-11-19 的 v1.0.0 记录及 11-20 的 Phase 2A-FINAL 签核与随后的版本讨论 | 历史报告。Mode B 逐月复现、2022 对账、来源归因、G1–G7 和拟议冻结。对象路径见交接，六份原件尚待导入。 |
| C3 | `catalyst300_DMS_official_allocations_2003_2026.csv`、`catalyst300_DMS_official_allocations_QC_insample.csv`、`catalyst300_DMS_official_allocation_return_reconciliation_2023-03_to_2026-07.csv`、`catalyst300_DMS_official_monthly_returns_2025-11_to_2026-10.csv` | 文件核对了表头与样例。分别是长窗配置、短窗配置、配置与可取得收益对账、滚动 12 月公布收益。对账表中缺失收益留空；配置可因四舍五入合计 99.9%。 |
| F1 | `etf_rotation_2x_fidelity_audit.md`；`Pasted markdown.md` 标题为 FinLab 2x ETF Rotation — Phase 2 Fidelity Closure Audit (v0.3.3)；对话《研究两倍ETF轮动策略》Phase 3 v13、Phase 4B R7b | 前两份为文件核对；v13 ID 和 R7b 长样本数字来自历史运行报告。 |
| Q1 | 对话《QLD 200均线 轮动策略》的 Runs and validation 表；`qqq_qld_sma200_v1_3_0_research.py` | 历史表给出三次 5 bps Replay 的完整 ID。源码文件头可确认 v1.3.0 的新增候选和默认请求日期。 |
| Q2 | 对话《设计QQQ杠杆策略》，尤其 Phase 9B-1 / 9B-2 | 历史报告。涉及日期归属、请求日期与实际数据尾端、日终与平台回撤差异。 |
| R1 | `Quant_Strategy_Candidates_20pct_30dd_2026-11-15.md`；《研究Triad 135》《研究Calculated Risk 250》 | 候选报告已读，收录 15 项，13 项保留为线索、2 项降级。作者公布回测、项目复现、实盘记录分别登记。 |

## 迁移边界与未决项

- 本次按原字节复制 V1 的两份元数据。C1 有早期实现描述，不能作为后来冻结的八个源文件的替身。第三方配置和月收益表仅列索引。
- Phase 2A-FINAL 的历史报告和当前可恢复快照是两个检查项。原始 Object Store 证据、明细表和源文件齐备后，才能独立复核签核。
- 本迁移文档已导入 GitHub 私有仓库；QC 同步、账户等级、Mia REST 权限和 Alpaca 实盘状态尚未验证。完整源码、原始证据和可复现回测仍待迁移。
