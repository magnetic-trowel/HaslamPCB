#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""atcommit.py REPO COMMIT -> JSON with licence files + README licence lines + kicad files at that exact commit."""
import hashlib, json, os, re, subprocess, sys
from haslambench.manifest import check_url  # bench venv (README); the URL and the SHA come from found records
from excerpt import UNTRUSTED, licence_file, licence_lines
S = os.environ.get('HASLAM_SOURCING_CACHE', os.path.expanduser('~/.cache/haslam-sourcing'))
url, sha = check_url(sys.argv[1].rstrip('/')), sys.argv[2]
if not re.fullmatch(r'[0-9a-f]{40}', sha):
    sys.exit(f'commit must be a full 40-hex SHA, not {sha!r}')
# the URL's hash keeps foo-bar/baz and foo/bar-baz apart
d = os.path.join(S, 'clones_at', re.sub(r'[^A-Za-z0-9]+', '_', url.split('://')[-1]) + '_' + hashlib.sha256(url.encode()).hexdigest()[:8] + '_' + sha[:10])
def g(*a, check=True):
    return subprocess.run(['git', '-C', d, *a], capture_output=True, check=check, timeout=900).stdout.decode('utf-8', 'replace')
if not os.path.isdir(d):
    os.makedirs(d); g('init', '-q'); g('remote', 'add', '--end-of-options', 'origin', url)
    r = subprocess.run(['git', '-C', d, 'fetch', '-q', '--depth', '1', '--filter=blob:none', '--end-of-options', 'origin', sha], capture_output=True, env=dict(os.environ, GIT_TERMINAL_PROMPT='0'), timeout=900)
    if r.returncode:
        print(json.dumps({'repo': url, 'commit': sha, 'error': r.stderr.decode()[-300:]})); sys.exit(1)
files = g('ls-tree', '-r', '--name-only', sha).splitlines()
lic = [f for f in files if re.search(r'(^|/)(LICEN[CS]E|COPYING)[^/]*$', f, re.I) and f.count('/') <= 3]
readme = [f for f in files if re.search(r'(^|/)README[^/]*$', f, re.I) and f.count('/') <= 2]
out = {'repo': url, 'commit': sha, 'untrusted': UNTRUSTED, 'license_files': {p: licence_file(g('show', f'{sha}:{p}')) for p in lic[:6]},
       'readme_license_lines': {p: licence_lines(g('show', f'{sha}:{p}')[:80000], r'licen[cs]|CERN|Creative Commons|CC[- ]BY|non-?commercial|all rights')
                                for p in readme[:4]},
       'kicad_pcb': [f for f in files if f.endswith('.kicad_pcb')][:50]}
print(json.dumps(out))
