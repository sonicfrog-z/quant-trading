# RQ3-FINAL independent source identity verification

**Status: SOURCE_IDENTITY_VERIFIED** (local verification of supplied exports, 2026-11-27 Pacific time). QC project 39591404. This is not a new release or independent rerun of a backtest.

- Original RQ3-FINAL export: `project(3).zip`, SHA-256 `a6b7fb8c02a9054781591c09dde5e4056468313110fd9e1c58eb5a4399beb2d4`.
- Final restored export: `project(5).zip`, SHA-256 `75f756ca605569662a8f6d853d6b96c26f840ce2827841c9b56e47387032f410`.
- Both ZIP CRC checks passed; 25 non-directory entries each. Byte-for-byte equality of all entries (15 root modules + 9 version files + QC CATALOG.py); no added, missing or changed files. All 25 Python files passed local AST parsing. ZIP container hashes differ; entry contents do not.
- The original ZIP hash and all 15 root entry hashes match the [RQ3-FINAL MANIFEST](../../../../strategies/catalyst300/snapshots/qc-39591404-2026-11-24-rq3-final/MANIFEST.json). The ten version entries are compared with the original QC export, not the separately maintained GitHub version catalog.
- Intermediate `project(4).zip` differed only at main.py line 463: the space after the closing brace of the allocation f-string had moved inside the expression. Its main.py SHA-256 was `4b00e2295dd8795be2b2a1e9b440ad0dbec5fed26ab533563fcd672540dacfcc`; its byte size was unchanged. Mia corrected exactly that line; final main.py matches the manifest. No new backtest was required for the log-format-only correction.
- Mia-reported GATE7 `bc7f3067595b840d9b7585d9107d785e`: compile clean; 52/52 filled, 0 invalid; realized Net Profit $144,148.48, volume $3,905,772.85, RECON 41/41, drawdown 13.600%, reported p-value 0.06547523334049876; COMPARE 15/37 is a known legacy-baseline mismatch, not proof of full order identity. End $251,675.96, final mark Friday Aug 28, 2026 (Aug 29 UTC boundary). GATE7 preceded the final formatting correction; no independent engine rerun performed here.

## Verified entry digests (both ZIPs)

| Relative path (under project/) | Bytes | SHA-256 |
|---|---:|---|
| `catalyst300_baseline.py` | 2823 | `fb89f040064ae841136b47f2bf22b27ea3405d77c78a56ffb48bd0f17b7ce12a` |
| `catalyst300_core.py` | 10329 | `f3dec66a77b819058d3241cbc85952220cd7498fbb68bb6e18f692de981a5375` |
| `catalyst300_history.py` | 15415 | `3b490a89d846d7b6d07866b93f7e5a196838c9d2c9d29020f0fea97cd0f1aaca` |
| `catalyst300_official_alloc.py` | 8956 | `3e5a3fbd12d06ad1663a081d2ecdedf80e01e0c5f6dadc514dc2af0de167a4f6` |
| `catalyst300_p2a2.py` | 30035 | `248e3e6020c4deea5e8bf22e84d12a9eb070ed7963eca4f24cd97eb9849635fd` |
| `catalyst300_p2a3.py` | 6550 | `75de34d8147fab13cf3ce7ba55b2e2a65d8998ad4f2ddabe662127dc455e4b04` |
| `catalyst300_p2a3b.py` | 29697 | `6aac6bd7a144cf7e67873c685566d61a4368daf8bb8d0d85759c18c1524937fc` |
| `catalyst300_p2a3g.py` | 30263 | `100d9886b0d43162a87288279c36d2f27efa93500423b397a05229f8704f7427` |
| `catalyst300_p2b1.py` | 27069 | `89d2cf8cc379179f192e9c17fd8849a0601cc4d0215a2f3c1c27e6a04d2fd466` |
| `catalyst300_p2b2a.py` | 19581 | `3ea5dbed50f62348fbe0d8527df345da1907a35ed63c2c41670638a1d02e5bf7` |
| `catalyst300_p2b2b.py` | 24732 | `84943f5b47da871d3bba6a99b6f7b68b91e76dede644c9a8cf175d560088fef0` |
| `catalyst300_perf.py` | 7143 | `cca05b2dc1194ea596b7a824c26a17a100b6712d3a2325d90fa1e256e6dbb9ae` |
| `catalyst300_recon.py` | 20893 | `d33fae30e4a606d3daf0166a23df488e72779dbfbf1ba27207242d406136e0c0` |
| `catalyst300_tests.py` | 16137 | `5daa311f0f25318ffde11d94cb44006d7dbb465d71e2fe206edba4d19dc97155` |
| `main.py` | 30278 | `6041c09f8775390a217a199f817c887109e0987c131bf764b4ab090e6f635969` |
| `versions/CATALOG.py` | 1525 | `5d71619526de212aa68f4164cb47acc5b606b140d456864ca37a6883a02f2072` |
| `versions/v1_0_0/catalyst300_baseline_v1_0_0.py` | 2823 | `fb89f040064ae841136b47f2bf22b27ea3405d77c78a56ffb48bd0f17b7ce12a` |
| `versions/v1_0_0/catalyst300_core_v1_0_0.py` | 10329 | `f3dec66a77b819058d3241cbc85952220cd7498fbb68bb6e18f692de981a5375` |
| `versions/v1_0_0/catalyst300_history_tests_v1_0_0.py` | 10090 | `354cce85a1fedb24d8b3d02be566e7b31928a89bfb6d82345c682d9b9dd6724a` |
| `versions/v1_0_0/catalyst300_history_v1_0_0.py` | 15415 | `3b490a89d846d7b6d07866b93f7e5a196838c9d2c9d29020f0fea97cd0f1aaca` |
| `versions/v1_0_0/catalyst300_perf_v1_0_0.py` | 7143 | `cca05b2dc1194ea596b7a824c26a17a100b6712d3a2325d90fa1e256e6dbb9ae` |
| `versions/v1_0_0/catalyst300_recon_v1_0_0.py` | 18069 | `9f06c439648b51fcf18dc66fb2954d5efcb3faf77a8ee99673f98dab8c914d3d` |
| `versions/v1_0_0/catalyst300_tests_v1_0_0.py` | 16137 | `5daa311f0f25318ffde11d94cb44006d7dbb465d71e2fe206edba4d19dc97155` |
| `versions/v1_0_0/main_v1_0_0.py` | 30020 | `8f49cf7c2db98075b71d752ffd78c6a6c14fd9182f1ea088938a0df298d2f8fa` |
| `versions/v1_0_0/VERSION.py` | 3316 | `7ca7c1897f8ad8b4e5e98caecc4b7b946632868953185da1502706d49e06e386` |

The ZIPs were supplied in chat and are not added to GitHub by this archive. This record certifies the exported files, not the continuing state of the cloud project after export. It does not recover lost RQ3-BP experimental source or certify Object Store bytes.
