# Independent source verification

Input project(10).zip SHA-256: `c8f8925d3c022a264f70d7eb24548652ed869edf58f0385a2011329ac7acee59`.
Prior project(9).zip SHA-256: `405df524e13917996003d4566e72d22466e8338efad3ef6a1a6157a09b6b7352`.

11 exported files, 9 Python AST parses passed, 8 unchanged from R1, 2 modified, 1 added. Actual main.py 20,625 B vs reported 20,624 B; exact historical run source not independently accessible.

| File | Bytes | SHA-256 | R1 comparison |
|---|---:|---|---|
| catalyst300_baseline.py | 2823 | `fb89f040064ae841136b47f2bf22b27ea3405d77c78a56ffb48bd0f17b7ce12a` | unchanged |
| catalyst300_core.py | 10329 | `f3dec66a77b819058d3241cbc85952220cd7498fbb68bb6e18f692de981a5375` | unchanged |
| catalyst300_frozen_main.py | 30290 | `0958ac62105207a5bd01c1d6cfd1290b3e44c3f41d8de2916832e4d2332b0d91` | unchanged |
| catalyst300_live.py | 30398 | `c1751a316ad145d5834cad20458a6c9f14a19aabc75b5d3004993f0b56afc4b4` | modified |
| catalyst300_live_tests.py | 2844 | `64c3b58d2b336cf8399b413aeae7d03443b13aa95a72ce72db8452cb39df8cbc` | added |
| catalyst300_perf.py | 7143 | `cca05b2dc1194ea596b7a824c26a17a100b6712d3a2325d90fa1e256e6dbb9ae` | unchanged |
| catalyst300_recon.py | 20893 | `d33fae30e4a606d3daf0166a23df488e72779dbfbf1ba27207242d406136e0c0` | unchanged |
| catalyst300_tests.py | 16137 | `5daa311f0f25318ffde11d94cb44006d7dbb465d71e2fe206edba4d19dc97155` | unchanged |
| main.py | 20625 | `03c03406e15b5c1bd8c5a1c1088d6964404c8727a29cffe140d3507b0d2f6947` | modified |
| mia.ipynb | 710 | `ed2503f85875c99f794c12c92d4d70d0ce3f265fc1fb074e8822022358dfb9c0` | unchanged |
| research.ipynb | 1029 | `af27200522531d426185f4daa25d23610c164134e3ab7fdf38919616d0d5b344` | unchanged |

## Core test run

Executed actual uploaded catalyst300_tests.run_all_tests() with local Python, 43/43 PASS. This is a pure-Python core test, not LEAN or brokerage verification. No source edited.
