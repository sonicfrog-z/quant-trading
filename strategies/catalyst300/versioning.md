# Catalyst300 版本、冻结与恢复

**已核对的原设计**来自 [CATALOG.py](versions/CATALOG.py) 和 [v1.0.0 VERSION.py](versions/v1_0_0/VERSION.py)。两份文件均是 Python 文档字符串。前者维护全局版本列表和升级规则，后者记录某一版的归档清单、验证 run、恢复参数及逐项验收值。

## 目录与命名

| 位置 | 用途 |
|---|---|
| `strategies/catalyst300/versions/CATALOG.py` | Catalyst300 的单一目录索引，版本由旧到新登记。 |
| `strategies/catalyst300/versions/v1_0_0/VERSION.py` | 2026-11-17 签核的 Real ETF 版本 manifest。 |
| `strategies/catalyst300/versions/v1_0_0/<module>_v1_0_0.py` | 八个原模块各有字节级归档，恢复时去掉版本后缀，放回该 QC 项目根目录。八项只在既有 manifest 中列出，本包未收录源码。 |
| `strategies/catalyst300/versions/v1_1_0/` | 之前讨论的 Phase 2A Mode B 归档候选。只有取得实存清单并通过恢复后才可登记为已冻结。 |

原文件校验值为本次对收到的文件字节计算，仅覆盖这两份文档。

| 文件 | 字节 | SHA-256 |
|---|---:|---|
| CATALOG.py | 1525 | `5d71619526de212aa68f4164cb47acc5b606b140d456864ca37a6883a02f2072` |
| VERSION.py | 3316 | `7ca7c1897f8ad8b4e5e98caecc4b7b946632868953185da1502706d49e06e386` |

## 原有升级规则

- **PATCH** 用于元数据、版本标识、日志和文档；交易须一致，重跑回归门槛。
- **MINOR** 用于新增研究或诊断模块，交易逻辑保持一致。
- **MAJOR** 用于交易规则、执行或状态机变更；重新签核并形成新的冻结参考。

v1.0.0 的八个根模块有变更时，新建版本目录，重新归档八个模块及新增依赖，保留历史目录。不要把目录重构、自动格式化、换行转换带进原始快照。旧清单以字节数和 lint 行号交叉检查；等长度仍可能内容不同，后续冻结建议再逐文件核对 SHA-256。原设计将 `mia.ipynb`、Object Store 证据和探针回测排除在源码归档外。证据用不可变的引用和摘要与版本关联。

## 恢复验收

1. 在隔离的工作副本读取八个归档，按原名还原，例如 `main_v1_0_0.py` → `main.py`。核对每个文件字节数、完整依赖及可取得的哈希。manifest 有完整列表。
2. 编译并使用 `mode=strategy`、`variant=p1c`、`compare_with=1`、`exports=1`、`fee_bps=0`、`slippage_bps=2`、`recon_rows=0`。选取相同数据尾端。
3. 对照 R-P2A2-REG-GATE5 `ff036eadba73ef5488cf735880ccd3db`，逐项比对 manifest，包括 52 成交、零无效、41/41 一致、870 行、期末 $253,233.92、费用 $0、平台统计及 p 值。旧 v9 比较预期为 matched=15、diffs=37，自第 16 单起出现 TQQQ 替换。记录逐项结果、恢复使用的新 run ID 与首次差异。
4. 原始签核 R-P1C-2 `b6163f0e15b97c448d45c12e46614bcd` 的截止日是 2026-08-18，期末 $253,087.66。目录将扩尾数值称作 canonical verification targets，而版本 manifest 明确区分 canonical run 与 restore gate。报告中始终写明是哪一种引用。

## 后续冻结建议 · 待审核

Phase 2A 若仅新增隔离的历史研究模块，可按 MINOR 评估 `v1.1.0`；若实际改动影响根策略的下单、交易状态或执行，按原 MAJOR 规则重新判断。收齐真正使用的 Mode B 数据日期处理、历史重放、代理构建、验证代码及数据版本引用，逐项取摘要，执行一次从空工作副本开始的恢复。通过后再追加目录记录并考虑 Git tag。Git tag 要指向实际可恢复的提交，名称须区分 Real ETF 与历史 Mode B。此包未登记新版本。
