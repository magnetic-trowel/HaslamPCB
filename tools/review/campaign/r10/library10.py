# SPDX-License-Identifier: GPL-3.0-or-later
"""Acquire fixed public KiCad sources privately for an independent circuit panel.

Use the repository's pinned manifests, project path policy, SHA-256 checks,
host rules, bounded transfers and retry behavior. No checkout or code execution.
Do not commit source files or physical designs from the cache.
"""
from hashlib import sha256
import argparse
import json
from pathlib import Path
import re
from urllib.parse import urlparse

from haslambench import fetch
from haslambench.manifest import project_paths


def pick(manifests,prefixes):
    if len(prefixes)!=len(set(prefixes)):
        raise ValueError("duplicate board request")
    candidates = [json.loads(line) for p in manifests for line in p.open(encoding="utf-8")]
    seen = set()
    for prefix in prefixes:
        if not re.fullmatch("[0-9a-f]{8,64}",prefix):
            raise ValueError("use committed PCB digest prefixes")
        row, = (v for v in candidates if v["pcb_sha256"].startswith(prefix))
        if (row["source"]!="github" or urlparse(row["repo"]).netloc!="github.com" or
                not re.fullmatch("[0-9a-f]{40}",row["commit"]) or
                row["license_tier"]!="permissive" or set(row["tags"]) & set(fetch.NO_FETCH_TAGS) or
                not row["pcb_path"].endswith(".kicad_pcb") or not row["sch_path"].endswith(".kicad_sch") or
                row["pcb_sha256"] in seen):
            raise ValueError("inadmissible board descriptor")
        seen.add(row["pcb_sha256"])
        yield prefix,row


def acquire(directory, prefix, entry):
    out = directory/prefix
    out.mkdir(parents=True,exist_ok=True)
    # Fetch only original bytes, one request at a time on a single host.
    # No fallback to an unpinned board or a repaired project.
    paths = dict(kicad_pcb=entry["pcb_path"],kicad_sch=entry["sch_path"],**project_paths(entry))
    receipts = {}
    for suffix,name in paths.items():
        dest = out/("source."+suffix)
        url = fetch._raw_url(entry["repo"],entry["commit"],name)
        if not dest.is_file():
            if not fetch._download(url,dest):
                if suffix=="kicad_dru":
                    continue
                raise ValueError("unavailable "+suffix)
        digest = sha256(dest.read_bytes()).hexdigest()
        if suffix=="kicad_pcb" and entry["pcb_sha256"]!=digest:
            raise ValueError("physical digest mismatch")
        if suffix in ("kicad_pcb","kicad_sch") and not dest.read_bytes().lstrip().startswith(
                ("("+suffix).encode()):
            raise ValueError("invalid native source")
        receipts[suffix] = digest
    record = dict(license=entry["license"],commit=entry["commit"],files=receipts)
    lock = out/"files.json"
    if lock.exists():
        if json.loads(lock.read_text())!=record:
            raise ValueError("changed pin")
    else:
        lock.write_text(json.dumps(record,sort_keys=True,indent=1))
    return record


if __name__=="__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("directory",type=Path)
    ap.add_argument("manifest",type=Path)
    ap.add_argument("prefix",nargs="+")
    ap.add_argument("--dry",action="store_true")
    args = ap.parse_args()
    approved = list(pick([args.manifest],args.prefix))
    failed = False
    for prefix,row in approved:
        if args.dry:
            print(prefix,row["layers"],row["nets"],row["footprints"])
            continue
        try:
            r = acquire(args.directory,prefix,row)
            print(prefix,"pinned",list(r["files"]),flush=True)
        except (ValueError,OSError,RuntimeError) as exc:
            failed = True
            print(prefix,type(exc).__name__,flush=True)
    raise SystemExit(failed)
