# Source verification

Exact ZIP project(20261201-052618).zip SHA-256 `59434305852efe119b2bda216de2c2691937a1aa9a1f000f5ade12cbf4c85427`. Compared with project(10).zip (prior 3B3 export; archived SHA identity previously confirmed). 17 files, 15 Python AST parses. Core test count 43; prior review 43/43 pass. No source edits.

| File | Bytes | SHA-256 | Change |
|---|---:|---|---|
| catalyst300_baseline.py | 2823 | `fb89f040064ae841136b47f2bf22b27ea3405d77c78a56ffb48bd0f17b7ce12a` | unchanged |
| catalyst300_capsafe.py | 8702 | `8c981da4f0bdd50f7d0d87c3f9109db284dcfed62ef812e64b021bc2bf33e451` | added |
| catalyst300_core.py | 10329 | `f3dec66a77b819058d3241cbc85952220cd7498fbb68bb6e18f692de981a5375` | unchanged |
| catalyst300_e1.py | 15004 | `8f3049b0c6243d8ebd45034afdc37ecdc2b80be581f8df1045f3a47627eea6d6` | added |
| catalyst300_e2.py | 16708 | `09f1fdcc0f7e9a232655efd34c5b364c7cdc3db6ed2947f4572198657349d586` | added |
| catalyst300_frozen_main.py | 30290 | `0958ac62105207a5bd01c1d6cfd1290b3e44c3f41d8de2916832e4d2332b0d91` | unchanged |
| catalyst300_g4b.py | 16943 | `6f715aff19943ea572add9f946eba1fc6b3971b76964f257fe5f4bffccbe5412` | added |
| catalyst300_live.py | 30398 | `c1751a316ad145d5834cad20458a6c9f14a19aabc75b5d3004993f0b56afc4b4` | unchanged |
| catalyst300_live_tests.py | 2844 | `64c3b58d2b336cf8399b413aeae7d03443b13aa95a72ce72db8452cb39df8cbc` | unchanged |
| catalyst300_minprobe.py | 6096 | `874a2b0ad8ff60f647e86751fe6aa65650d245ef83798c7e66d0a8be13f96bbb` | added |
| catalyst300_navlog.py | 2313 | `2891e119b97b843643dadc17754b48b3cb91218fb78f2ed4dfbe725abe47395c` | added |
| catalyst300_perf.py | 7143 | `cca05b2dc1194ea596b7a824c26a17a100b6712d3a2325d90fa1e256e6dbb9ae` | unchanged |
| catalyst300_recon.py | 20893 | `d33fae30e4a606d3daf0166a23df488e72779dbfbf1ba27207242d406136e0c0` | unchanged |
| catalyst300_tests.py | 16137 | `5daa311f0f25318ffde11d94cb44006d7dbb465d71e2fe206edba4d19dc97155` | unchanged |
| main.py | 29693 | `f008663268a172e11ef0a275721307e577c8fc504e8ad71b412a665f59f6e953` | modified |
| mia.ipynb | 818 | `d5e15c02b7c972d7cfc62811e923cf23d6799840b2a69639b6bc271baa49f28f` | modified |
| research.ipynb | 1029 | `af27200522531d426185f4daa25d23610c164134e3ab7fdf38919616d0d5b344` | unchanged |

Full Git blob identity in snapshot MANIFEST.json. 9 identical, 2 modified (main.py, mia.ipynb), 6 added. No source provenance claim for every historical run. Prior local mock review summarized in INDEPENDENT_REVIEW.md. No LEAN rerun or brokerage action.
