# Source verification

Exact original ZIP and original three report attachments preserved as source files and report copies respectively (ZIP itself not committed; individual members exact).

| File | Bytes | SHA-256 | Phase 3C comparison |
|---|---:|---|---|
| catalyst300_baseline.py | 2823 | `fb89f040064ae841136b47f2bf22b27ea3405d77c78a56ffb48bd0f17b7ce12a` | unchanged |
| catalyst300_capsafe.py | 8702 | `8c981da4f0bdd50f7d0d87c3f9109db284dcfed62ef812e64b021bc2bf33e451` | unchanged |
| catalyst300_core.py | 10329 | `f3dec66a77b819058d3241cbc85952220cd7498fbb68bb6e18f692de981a5375` | unchanged |
| catalyst300_d3.py | 26571 | `ce5a1d6c2fd1b91a0291bb50330a31e8abbdeef03588c8b5a676b59b8c72c49a` | new |
| catalyst300_d4.py | 18797 | `16f51b3451021703b9dac6fa33504bdb2533f3bfc1a06c439f8abc82df7dac91` | new |
| catalyst300_d4_tests.py | 16394 | `99ec4c40fd3b16f2650acc9f783e8343c1136b0cb9b4112f932f3fbbc67962d4` | new |
| catalyst300_e1.py | 15004 | `8f3049b0c6243d8ebd45034afdc37ecdc2b80be581f8df1045f3a47627eea6d6` | unchanged |
| catalyst300_e2.py | 16708 | `09f1fdcc0f7e9a232655efd34c5b364c7cdc3db6ed2947f4572198657349d586` | unchanged |
| catalyst300_frozen_main.py | 30290 | `0958ac62105207a5bd01c1d6cfd1290b3e44c3f41d8de2916832e4d2332b0d91` | unchanged |
| catalyst300_g4b.py | 16943 | `6f715aff19943ea572add9f946eba1fc6b3971b76964f257fe5f4bffccbe5412` | unchanged |
| catalyst300_live.py | 30398 | `c1751a316ad145d5834cad20458a6c9f14a19aabc75b5d3004993f0b56afc4b4` | unchanged |
| catalyst300_live_tests.py | 2844 | `64c3b58d2b336cf8399b413aeae7d03443b13aa95a72ce72db8452cb39df8cbc` | unchanged |
| catalyst300_minprobe.py | 6096 | `874a2b0ad8ff60f647e86751fe6aa65650d245ef83798c7e66d0a8be13f96bbb` | unchanged |
| catalyst300_navlog.py | 2313 | `2891e119b97b843643dadc17754b48b3cb91218fb78f2ed4dfbe725abe47395c` | unchanged |
| catalyst300_perf.py | 7143 | `cca05b2dc1194ea596b7a824c26a17a100b6712d3a2325d90fa1e256e6dbb9ae` | unchanged |
| catalyst300_recon.py | 20893 | `d33fae30e4a606d3daf0166a23df488e72779dbfbf1ba27207242d406136e0c0` | unchanged |
| catalyst300_tests.py | 16137 | `5daa311f0f25318ffde11d94cb44006d7dbb465d71e2fe206edba4d19dc97155` | unchanged |
| main.py | 30322 | `c0c41ffda5b6f0beffdfda03676c44292f75fa535ea0ddbf8d61ba6394d1b513` | modified |
| mia.ipynb | 818 | `d5e15c02b7c972d7cfc62811e923cf23d6799840b2a69639b6bc271baa49f28f` | unchanged |
| research.ipynb | 1029 | `af27200522531d426185f4daa25d23610c164134e3ab7fdf38919616d0d5b344` | unchanged |

18/18 Python AST parse. Prior independent review 43/43 core tests and seven focused controller mocks. No independent LEAN runs. Original evidence output and script preserved. 30,322 byte main differs by one byte from reported 30,321; exact ZIP authoritative.
