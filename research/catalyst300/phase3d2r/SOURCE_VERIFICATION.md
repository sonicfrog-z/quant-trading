# Source verification

ZIP `project(20261201-220436).zip` SHA-256 `47cd91019c162342719df97194cf6b262ef1915f4eb070d94b305570d99b6484`; 100,316 bytes, 22 files, 323,879 uncompressed bytes. All source bytes match extracted review files; all 20 Python files AST parse. Compared to actual prior export `project(20261201-190235).zip` (SHA-256 `ca421983f5696a6b31f759491c950b258ae74c34dcf3e651203675f4048e63bd`), prior archive commit `4b57b5d3ed58b109b8e5c3b9f3ff3b3bd7c97355`.

| File | Prior bytes | Current bytes | Status | SHA-256 |
|---|---:|---:|---|---|
| catalyst300_baseline.py | 2823 | 2823 | unchanged | `fb89f040064ae841136b47f2bf22b27ea3405d77c78a56ffb48bd0f17b7ce12a` |
| catalyst300_capsafe.py | 8702 | 8702 | unchanged | `8c981da4f0bdd50f7d0d87c3f9109db284dcfed62ef812e64b021bc2bf33e451` |
| catalyst300_core.py | 10329 | 10329 | unchanged | `f3dec66a77b819058d3241cbc85952220cd7498fbb68bb6e18f692de981a5375` |
| catalyst300_d3.py | 26571 | 29182 | modified | `e804cbb4da4dc340503d4cd994b69118e0f9e87ebe1e375a44669eea72e871eb` |
| catalyst300_d4.py | 18797 | 30393 | modified | `1dd6edbce45d6bb85791bb0d27a6cee84f993bc688f3113ad3c0d84b4366fc12` |
| catalyst300_d4_tests.py | 16394 | 19091 | modified | `453d77cdf1ae10cf49391694ea2fe086141433c5f2d07ca6553868172dd737a4` |
| catalyst300_d4r_tests.py | — | 18067 | new | `132636ef19200e2658c1ef4cc34a5178560634c87b39804691388353f479a014` |
| catalyst300_e1.py | 15004 | 15578 | modified | `17454ed00f5528d9ae68685fcaac7f544e17f52ec033f9cad752b0413a789b35` |
| catalyst300_e2.py | 16708 | 17778 | modified | `e4d64cbf8e65fe7158cd5f9227c1d60351d81d0c39405831f61ebecb3e935fd7` |
| catalyst300_frozen_main.py | 30290 | 30290 | unchanged | `0958ac62105207a5bd01c1d6cfd1290b3e44c3f41d8de2916832e4d2332b0d91` |
| catalyst300_g4b.py | 16943 | 16943 | unchanged | `6f715aff19943ea572add9f946eba1fc6b3971b76964f257fe5f4bffccbe5412` |
| catalyst300_live.py | 30398 | 30376 | modified | `0624d55b7e64e033df90879777eee4d807a5cfc4212032513c2f365981f7d74a` |
| catalyst300_live_invalid.py | — | 1458 | new | `3a4e469fefcc1a34a6ebe5296ae7ce217ac1498587c63e995ad295979726e0c6` |
| catalyst300_live_tests.py | 2844 | 2844 | unchanged | `64c3b58d2b336cf8399b413aeae7d03443b13aa95a72ce72db8452cb39df8cbc` |
| catalyst300_minprobe.py | 6096 | 6096 | unchanged | `874a2b0ad8ff60f647e86751fe6aa65650d245ef83798c7e66d0a8be13f96bbb` |
| catalyst300_navlog.py | 2313 | 7565 | modified | `2a2a11e5f6d62ce0b8a8a7d355e445be59cccac59dbf4e0e4fd95855993ced5d` |
| catalyst300_perf.py | 7143 | 7143 | unchanged | `cca05b2dc1194ea596b7a824c26a17a100b6712d3a2325d90fa1e256e6dbb9ae` |
| catalyst300_recon.py | 20893 | 20893 | unchanged | `d33fae30e4a606d3daf0166a23df488e72779dbfbf1ba27207242d406136e0c0` |
| catalyst300_tests.py | 16137 | 16137 | unchanged | `5daa311f0f25318ffde11d94cb44006d7dbb465d71e2fe206edba4d19dc97155` |
| main.py | 30322 | 30344 | modified | `3e73d26e631193964b97a87decadd421ef2be4370269f09a529d211fad758af2` |
| mia.ipynb | 818 | 818 | unchanged | `d5e15c02b7c972d7cfc62811e923cf23d6799840b2a69639b6bc271baa49f28f` |
| research.ipynb | 1029 | 1029 | unchanged | `af27200522531d426185f4daa25d23610c164134e3ab7fdf38919616d0d5b344` |

12 unchanged, 8 modified, 2 added, zero removed in QC export. All 22 files are new paths in this append-only GitHub snapshot. Actual main 30,344 B and D4R tests 18,067 B; 22/25 files leaves 3 slots, not 4 as in report. Reported 30,400 cap is not independently verified as bytes vs characters. Original core and frozen engine unchanged.

Independent test script and output retained verbatim. Script expects source modules alongside it; copy to a temporary extracted snapshot directory, run `python review_checks.py` there. Mocks and AST-extracted classes are not LEAN runtime. Output includes CORE 43/43 (nonlegacy 40/40), 28 D4R tests PASS and eight EXTRA failures. No new LEAN run, remote account or broker test, or independent raw performance reconstruction.
