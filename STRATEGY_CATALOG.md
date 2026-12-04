# 策略目录与运行台账

截至 2026-11-20。来源编号见 [项目证据索引](PROJECT_CONTEXT.md)。表中金额为 USD。所有成绩都是既有回测或参考重建；本次迁移仅核对资料、ID 与注明的算术。只有可辨认口径的 Sharpe 才填入相应列。

## Catalyst300

| 运行与性质 | Backtest ID | 已记录的结果与用途 |
|---|---|---|
| Phase 1 早期 v9 | `4f0416efda68c657910540ef08b4881d` | $214,719.68，52 orders。旧交易比较基线。C1 |
| Phase 1B · R-V9REF | `f9258119f9d8d0d93ff2da25815bb12f` | $214,367.12，52 orders，零拒单。与 v9 订单一致，期末估值日期不同。C1 |
| Phase 1B · R-T4 / R-P1B | `4a87d4334249cbac432a29d9b4d196d8` / `9a77371d8c101df7849f438e2f491eb2` | 前者 35/35 检查通过；后者 52 orders，与旧基线同窗成交一致。C1 |
| Phase 1B · R-DIAG2 / R-DIAG3 | `77a1138b3071cc6e4396e3aceddc535a` / `304d72fa4a0b263ff0d2f974cad10647` | 前者记录多余的周六行；后者修正后 869 个权益点，rf=0 Sharpe 1.359、历史 rf Sharpe 1.096、日度 MDD −13.60%、月末 MDD −10.42%。C1 |
| Phase 1B · R-EXA / R-BASE | `18d9d9305ee49cfc187c4277220bc13e` / `4e2af2ccfacbe386f644dc6fe49885f2` | 开盘执行对照累计 +112.161%；移除 Smart Leverage 对照累计 +82.469%。C1 |
| Phase 1B · QQQ 对照 R-DIAG / R-BH95 | `9c47863bc539d8d8449a50d4c2f15bbc` / `e6fd0976b330d097b1f02d51b267ab06` | 100% QQQ 累计 +141.565%，95% QQQ 累计 +134.487%。用于 Phase 1B 同引擎对照。C1 |
| v1.0.0 · R-P1C-2 | `b6163f0e15b97c448d45c12e46614bcd` | Real ETF 冻结签核，截至 2026-08-18 为 $253,087.66。V1 |
| v1.0.0 · R-P2A2-REG-GATE5 | `ff036eadba73ef5488cf735880ccd3db` | 恢复验收，2023-03-06 至 2026-08-21，$253,233.92，52 orders，日线账本 870 行，平台 Sharpe 1.096。V1 |
| v1.1.0 · Historical Reference Mode B SOURCE_FROZEN | `c3f68c52d5087181323dce3a7fbcacbb` (Mia R-MODEB-VERIFY) | 2003-05 至 2026-07，279 个月；Mode B CAGR 40.59%，OFFAL 40.56%，月末 MDD −27.21%；Mia 报告与 P3FRc 接受线逐项匹配。14 个源模块已归档；独立恢复明确跳过（非独立复现）。C2 + [归档](strategies/catalyst300/versions/v1_1_0/) |

Phase 1 的版本与长期代理重建使用不同样本和数据。长样本没有已核对的日度 MDD 或双 Sharpe。详情见 [Catalyst300 交接](research/catalyst300/phase2a_final.md)。

## QQQ SMA200 · QLD / SHY 轮动

信号观察 QQQ，进攻持 QLD，防御持 SHY。Replay 和 MOO 在研究中分别建模。v1.0.0 零成本 Replay 记录为 CAGR 23.45%、MDD −42.47%、期末 $268,063.97；同期 QQQ 约 19.05% / −35.12%。MOO 记录为 22.96% / −41.43%；关于 MOO 期末净值，两个摘要分别记为 $251,945.92 与 $251,972.15，待原始 run 区分。15 bps 场景的历史摘要记 CAGR 约 21.38%。来源 Q1。

**同一轮 5 bps 单边成本 Replay**，研究窗口记录为 2011-01-03 至 2026-08-14。以下逐行保留 Q1 的运行表。

| Run | Backtest ID | CAGR | MaxDD | 期末 NAV | Fills |
|---|---|---:|---:|---:|---:|
| baseline@5 | `72c21268ffb55aa3d3ce5609d17ffcb8` | 22.81% | −43.33% | $247,330.56 | 161 |
| vxn@5 | `a681187adbf821964adbb596274baa89` | 21.07% | −38.13% | $197,885.73 | 307 |
| low20@5 | `567aebba8efdc1d28e1734ed5669d946` | 19.54% | −36.69% | $162,117.49 | 369 |

Q1 称三次运行的 Shadow-A 期末净值均与引擎精确到分。两种提前降风险规则均降低了回撤，也增加成交并降低 CAGR；三者回撤均超过 30%。v1.3.0 研究代码列有 `vxn_confirm` 和 `staged_entry`，其成绩待对应运行记录。上表三次运行的双 Sharpe 均待取日序列。

## FinLab · 2× ETF 月度轮动

风险开启时在 QLD / SSO 之间选择，防御资产为 IEF / GLD / SHY；含 6% 触价止损。执行时点、止损基准价和重新入场月份影响复现。来源 F1。

| 记录 | 样本与成绩 | 阅读方式 |
|---|---|---|
| 作者页面的较早快照 | 2016-05-02 至 2026-10-26；CAGR 29.3%，MDD −22.2% | F1 审计记录的作者值，区间较项目的有效数据长。 |
| LEAN v0.3.3 · Phase 3 v13 | ID `8a6ca38ac47466f4ab66d0933e248db7`；截至 2026-08-18，$1,379,478.76，118 orders；QC Sharpe 1.012，Sortino 0.924；31/31 信号 MATCH。 | 历史签核。F1 的 v0.3.3 审计列组合 CAGR 29.01%、MDD −22.2%；独立日序列止于 08-17，CAGR 29.55%、rf=0 Sharpe 1.283。此处历史 rf 未核实。 |
| Phase 4A R7b / Phase 4B 修订台账 | ID `628f9993ff2b56502be78ab0274c914c`；首日 2007-05-01。信号账本截至 2026-08-17，$100,003.78 → $1,759,320.48；平台截至 08-18，$100,000 → $1,699,530.92。 | 长样本含 2008。聊天中 B0 表列 CAGR 15.52% 对 QQQ 16.31%，MDD −40.5% 对 −53.4%；日度 rf=0 Sharpe 0.820 对 0.789，策略平台 Sharpe 0.585；DGS3MO 获取失败，历史 rf 为 NA。B0 的年化和端点对应关系仍待原始导出。 |

**R7b 的单位需保留审计痕迹。** 原聊天摘要用了“+16.5932% / +15.9953%”字样。按上述美元端点直接相除，两条净值倍数分别为 **17.59254× / 16.99531×**，累计收益约 **+1,659.25% / +1,599.53%**。原报年度链的 17.5932 与展示精度下的信号账本端点也有微差。复核应回到原始年度链、基值与边界行，历史报表中的百分号不可直接用于收益排名。

F1 将 2023-08 止损至当年 11 月的再入场差异列为短窗偏离的主要原因。长期结果仍低于本项目的收益门槛，并超过回撤限值。另一篇 FinLab ETF rotation 文章是独立策略，不沿用这两笔 ID。

## QQQ / QLD / TQQQ / BIL 动态杠杆

| 历史运行 | CAGR | Sharpe（旧报告） | MaxDD | 结论与限制 |
|---|---:|---:|---:|---|
| V6 | 9.85% | 0.42 | −36.0% | Beta 0.55，1,912 orders；同期 QQQ 约 18.9% CAGR、Sharpe 0.72。 |
| B1 取消 BOTTOM | 5.79% | NA | −22.7% | 损失幅度下降，反弹参与率与 CAGR 同时下降。 |
| A2 | 10.205% | 0.443 | 待核 | 历史材料分别出现 −26.8% 和 −27.2%；待同一 run 的日终/平台定义。 |

来源 Q2。旧表 Sharpe 尚未映射到本项目双口径。请求窗口记为 2011-01-03 至 2026-11-10；V0 日收益审计发现有效数据在 8 月已结束。V0 的尾端不可直接外推到 V6、A2、D2 或 D3。完整 ID 和各自实际最后一个权益点待取。已有迭代不足以支持继续单靠调整杠杆来追赶 QQQ。

## 研究线索

| 策略 | 已掌握的范围 | 待确认 |
|---|---|---|
| Triad 135 | 已开展信号与依赖研究，属于 Calculated Risk 250 的组成部分。 | 对应冻结实现、QC ID、项目级绩效。 |
| Calculated Risk 250 | 研究记录描述为 70% Catalyst300 + 30% Triad135。 | 组合层再平衡、费用和共同日度净值；组件成绩不能按权重直接平均成组合 CAGR 或 MDD。 |
| 其他公开候选 | R1 收录 FinLab、In & Out、均值回归、DMS 等，保留原文链接和作者窗口。 | 复现优先级需用同窗含息 QQQ、费后日度结果更新。DMS Catalyst、Catalyst300、Calculated Risk 150 与 250 各自建档。 |

## Catalyst300 — R4 Preflight checkpoint（2026-12-04）

`PHASE_3D3A2D_R4_PREFLIGHT_ACCEPTED`：DEV 40154865 源码冻结，本地实现验收完成；331 项 Observer 断言与 Mia 报告的 296 项 Execution Regression 均通过。云端源码内容哈希未取得。Normal、Stress、Cloud Persistence 均待验收，非正式策略发布或实盘批准。见 [R4 研究记录](research/catalyst300/phase3d3a2d/README.md) 和 [冻结候选快照](strategies/catalyst300/snapshots/qc-40154865-phase3d3a2d-r4-preflight/README.md)。历史版本不变。
