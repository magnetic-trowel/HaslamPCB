# SPDX-License-Identifier: GPL-3.0-or-later
"""Bounded process dispatch for isolated layout-physics assays."""
from __future__ import annotations
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor, wait, FIRST_COMPLETED
import time, shutil, resource, traceback
from collections import defaultdict
import probe12 as p
from probe12 import g, l, r


def free():
    with open('/proc/meminfo') as f:
        for t in f:
            if t.startswith('MemAvailable:'):
                return int(t.split()[1]) // 1024
    raise RuntimeError('missing memory accounting')


def physical(item):
    root, plan, row, rec, pitch = item
    t0 = time.perf_counter()
    result = p.measure(root, plan, row, rec, pitch)
    return dict(result=result, seconds=time.perf_counter() - t0, cpu_s=time.process_time(),
        peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)


def tasks(root, folder, reuse):
    """Always recheck the authoritative PCB, rule sidecars and original probe receipt before reuse."""
    done = {}
    queue = []
    labels = g.frozen(root, root / 'audit.json')
    unique = {rec['job']: (row, rec) for row, rec in labels}
    groups = defaultdict(set)
    for row, rec in labels:
        if rec['chosen']:
            groups[row['board']].add(rec['job'])
    for job, (row, rec) in unique.items():
        code, cf, src, pitches = p.pages(root, folder, row, rec)
        for pitch in pitches:
            path = root / job / ('probe-' + str(pitch) + '.json')
            mx = next((x['predicted_MiB'] for x in cf['requirements'] if x['pitch_mm'] == pitch))
            label = job + '-' + str(pitch)
            cached = path.is_file()
            if not cached:
                for old in reuse:
                    source = old / job / path.name
                    if source.exists():
                        u = g.readpacket(source)
                        if u['binding'] == code and u['pitch_mm'] == pitch and (u['window_mm'] == cf['window_mm']):
                            g.entry(root, g.pin(folder), row, rec)
                            dest = path.with_suffix('.tmp')
                            shutil.copyfile(source, dest)
                            dest.replace(path)
                            break
            if path.is_file():
                u = g.readpacket(path)
                assert u['binding'] == code and u['pitch_mm'] == pitch and (u['window_mm'] == cf['window_mm'])
                done[label] = dict(status='cached' if cached else 'verified replay')
            else:
                queue.append((int(job not in groups[rec['board']]), -mx, label, (root, folder, row, rec, pitch)))
    return (done, sorted(queue))


def dispatch(root, folder, workers, mib, reuse=()):
    assert 0 < workers <= 4 and 0 < mib <= 7168
    t0 = time.perf_counter()
    stamp = dict(dispatch=l.sha(__file__), probe=l.sha(p.__file__),
        gates=l.sha(g.__file__), plan=l.sha(folder / 'fieldplan.json'),
        manifest=l.sha(root / 'manifest.json'), audit=l.sha(root / 'audit.json'))
    done, queue = tasks(root, folder, reuse)
    pending = {}
    problems = []
    n = len(queue) + len(done)
    print('pending', len(queue), 'replay', len(done), 'workers', workers, 'MiB', mib, flush=True)
    if not queue:
        return

    def check():
        assert all((v == l.sha(k) for v, k in zip(stamp.values(), [__file__,
            p.__file__, g.__file__, folder / 'fieldplan.json', root / 'manifest.json',
            root / 'audit.json'])))

    def log():
        filename = 'fieldjobs-' + str(stamp['manifest'][:12]) + '-' + str(int(time.time() - time.perf_counter() + t0)) + '.json'
        g.save(root / filename, dict(code=stamp, memory_mib=mib, workers=workers,
            jobs=done, elapsed_s=time.perf_counter() - t0))
    with ProcessPoolExecutor(max_workers=workers, max_tasks_per_child=1) as pool:
        while pending or queue:
            check()
            while len(pending) < workers and queue:
                room = min(mib - sum((item[1] for item in pending.values())), free() - 1536)
                idx = next((k for k, value in enumerate(queue) if -value[1] <= room), None)
                if idx is None:
                    break
                tier, negative, label, job = queue.pop(idx)
                pending[pool.submit(physical, job)] = (label, -negative)
            if not pending:
                log()
                raise MemoryError('insufficient measured headroom for queued probe')
            finished, _ = wait(pending, return_when=FIRST_COMPLETED)
            for fut in finished:
                label, reserved = pending.pop(fut)
                try:
                    report = fut.result()
                    record = dict(status='measured', predicted_mib=reserved, **report)
                    print(len(done) + 1, n, label[:8], report['result'], flush=True)
                except Exception as ex:
                    traceback.print_exc()
                    record = dict(status='error', exception=type(ex).__name__)
                    problems.append(label)
                done[label] = record
                log()
    check()
    log()
    if problems:
        raise RuntimeError(f'{len(problems)} failed jobs')
