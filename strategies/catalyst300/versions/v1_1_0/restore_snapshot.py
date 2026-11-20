#!/usr/bin/env python3
"""Restore Catalyst300 Mode B v1.1.0 source snapshot to a NEW empty directory."""
import argparse
import hashlib
import json
from pathlib import Path

p=argparse.ArgumentParser()
p.add_argument("archive_dir", type=Path, help="Directory containing MANIFEST.json")
p.add_argument("output_dir", type=Path, help="New empty output directory")
a=p.parse_args()
manifest=json.loads((a.archive_dir/"MANIFEST.json").read_text(encoding="utf-8"))
if a.output_dir.exists() and any(a.output_dir.iterdir()):
    raise SystemExit("Refusing to restore: output dir is not empty")
for record in manifest["modules"]:
    src=a.archive_dir/record["archive_path"]
    data=src.read_bytes()
    if len(data)!=record["bytes"] or hashlib.sha256(data).hexdigest()!=record["sha256"]:
        raise SystemExit("Checksum mismatch: "+str(src))
    dest=a.output_dir/record["original_path"]
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
print("Restored and verified",len(manifest["modules"]),"source files to",a.output_dir)
