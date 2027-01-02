# SPDX-License-Identifier: GPL-3.0-or-later
"""Non-authoritative audit replay of gates12 topology diagnostics only.

One board, one process. Feed only verified completed groups from the same
installation. The sole output is a separately typed packet on stdout. No
writes to study roots, no edited modules, no promotion to support/<board>.
"""
import argparse
import json
from pathlib import Path
import time
from types import FunctionType

import gates12 as g
from gates12 import l, plain

if not __debug__:
    raise RuntimeError("the frozen selector requires assertions enabled")

VERSION = "haslam.audit.support-replay/1"
COST = {"elapsed_s", "cpu_s", "peak_kib"}
CHECKSET_SHA = "c08d4edce59a94a2b18a90ffb092582ef3dd26a50c6694af9825f6f80d2338f6"


class ReplayGuard(AssertionError):
    """Stay outside the frozen selector's recoverable mesh exceptions."""


def require(value, message):
    if not value:
        raise ReplayGuard(message)


def decision(packet):
    return {k: v for k, v in packet.items() if k not in COST}


class NoSupport:
    """The existing file shortcut must never be used during replay."""
    def __truediv__(self, item):
        return self

    def exists(self):
        return False


def trace_table(packet):
    cells = {}
    for level in packet["trace"]:
        pitch = level["pitch"]
        for job, bad in [(k, {}) for k in level["passed"]] + list(level["withheld"].items()):
            key = (job, pitch)
            require(key not in cells and isinstance(bad, dict), "duplicate or invalid trace cell")
            cells[key] = bad
    return cells


class Replay:
    def __init__(self, folder, board, *, scalar=False):
        self.folder = Path(folder).resolve(strict=True)
        self.board = g.p.valid_label(board)
        self.code = l.sha(g.__file__)
        require(self.code == CHECKSET_SHA, "unexpected gates12 implementation")
        self.program = l.sha(__file__)
        self.plan = g.pin(self.folder)
        self.plan_id = l.digest(self.plan)
        self.config = self.plan["boards"][board]["geometry"]
        self.memo = {}
        self.donors = []
        self.anchor = {}
        self.kernel = g.mesh
        self.override = None
        if scalar:
            import scalar_claim
            self.override = scalar_claim.validate()
            self.kernel = scalar_claim.mesh

    def watch(self, path, required=None):
        path = Path(path)
        digest = l.sha(path) if path.exists() else None
        require(not required or digest == required, f"receipt mismatch for {path.name}")
        require(self.anchor.setdefault(path, digest) == digest, "changed input")
        return digest

    def verify(self):
        require(l.sha(__file__) == self.program and l.sha(g.__file__) == self.code, "changed program")
        require(l.digest(g.pin(self.folder)) == self.plan_id, "changed plan")
        if self.override:
            import scalar_claim
            require(self.override == scalar_claim.validate(), "changed scalar specialization")
        for path, digest in self.anchor.items():
            require((l.sha(path) if path.exists() else None) == digest, f"changed {path.name}")

    def seal(self, root):
        root = Path(root).resolve(strict=True)
        meta = {k: self.watch(root / (k + ".json")) for k in ("audit", "manifest")}
        group = [(row, rec) for row, rec in g.frozen(root, root / "audit.json")
                 if rec["board"] == self.board]
        require(group, "board absent from sealed manifest")
        meta["lock"] = l.digest([rec for _, rec in group])
        return root, group, meta

    def packet(self, root, meta, digest):
        path = root / "support" / (self.board + ".json")
        require(isinstance(digest, str) and len(digest) == 64, "explicit trusted support digest required")
        self.watch(path, digest)
        doc = g.readpacket(path)
        required = dict(schema=g.VERSION, board=self.board, program=self.code,
                        config=self.config, fieldplan=self.plan_id, lock=meta["lock"])
        for key, value in required.items():
            require(l.digest(doc[key]) == l.digest(value), f"mismatched support {key}")
        return doc

    def evaluate(self, root, group, source=None, source_id=None):
        """Only mesh diagnostics are supplied. All gate decisions use the unaltered code object."""
        supplied = trace_table(source) if source is not None else None
        staged, bindings, receipts = {}, {}, {}
        outputs, events = [], []

        def entry(_unused, plan, row, rec):
            job = rec["job"]
            jobroot = root / job
            receipts[job] = self.watch(jobroot / "native.json")
            native, saved = g.entry(root, plan, row, rec)
            if saved is not None:
                path, board, fills = saved
                require(path.parent.parent == jobroot and rec["case"] == self.plan["boards"][self.board]["case"],
                        "unexpected authoritative PCB or case")
                for stem in ("submitted.json", "refill.json", "saved.json", "refill.kicad_pcb"):
                    self.watch(path.parent / stem)
                for suffix in l.SIDES:
                    self.watch((path.parent / "refill.kicad_pcb").with_suffix(suffix))
                # bind() verifies the entire file/fixture/rule/edit lock. Human
                # jobs use candidate + snapshot[0], other jobs refill + [1].
                material = dict(board=self.board, job=job, case=rec["case"], lock=rec["lock"],
                                human=row["arm"] == "human", pcb=self.watch(path),
                                islands=self.watch(path.parent / "islands.json"),
                                config=self.config, plan=self.plan_id, selector=self.code)
                require(material["pcb"] and material["islands"], "missing geometry")
                bindings[path] = (job, l.digest(material), id(board), id(fills))
            return native, saved

        def mesh(path, board, fills, window, pitch):
            require(path in bindings, "unknown mesh input")
            job, material, bid, fid = bindings[path]
            require((id(board), id(fills)) == (bid, fid), "mesh input changed")
            require(window == self.config["window_mm"] and pitch in self.config["support_mm"],
                    "unplanned support")
            cell = (job, pitch)
            key = (material, pitch)
            if supplied is not None:
                require(cell in supplied, "incomplete donor trace")
                bad = supplied.pop(cell)
                if "mesh_error" not in bad:
                    staged[key] = bad
                return None, bad
            item = self.memo.get(key)
            events.append(dict(job=job, pitch=pitch, geometry=material, donor=item[1] if item else None))
            if item:
                return None, item[0]
            return self.kernel(path, board, fills, window, pitch)

        def capture(_unused, info):
            outputs.append(plain(info))

        # __globals__ is copied. There is no monkeypatch of a live study or
        # modification of gate functions. Reads use the caller's original root.
        selector = FunctionType(g.checkset.__code__,
                                dict(g.checkset.__globals__, entry=entry, mesh=mesh, save=capture))
        selector(NoSupport(), self.folder, group)
        require(len(outputs) == 1, "missing selector output")
        output = outputs[0]
        if source is not None:
            require(not supplied, "unexpected donor trace cell")
            require(l.digest(decision(output)) == l.digest(decision(source)), "donor selection mismatch")
            for key, bad in staged.items():
                prior = self.memo.get(key)
                require(not prior or l.digest(prior[0]) == l.digest(bad), "conflicting donor diagnostics")
            for key, bad in staged.items():
                self.memo.setdefault(key, (bad, source_id))
        return output, events, receipts

    def add(self, root, digest):
        root, group, meta = self.seal(root)
        donor = self.packet(root, meta, digest)
        replayed, _, receipts = self.evaluate(root, group, donor, digest)
        self.donors.append(dict(**meta, support=digest, native=receipts,
                                decisions=l.digest(decision(replayed))))

    def run(self, root, expected=None):
        root, group, meta = self.seal(root)
        output, events, receipts = self.evaluate(root, group)
        original = self.packet(root, meta, expected) if expected else None
        result = decision(output)
        if original is not None:
            require(l.digest(result) == l.digest(decision(original)), "fresh vs replay mismatch")
        self.verify()
        return dict(schema=VERSION, wrapper=self.program, selector=self.code,
                    scalar_override=self.override, independent_grade=False,
                    target=dict(**meta, native=receipts, compared=expected), sources=self.donors,
                    costs={k: output[k] for k in COST}, events=events,
                    mesh_calls=sum(x["donor"] is None for x in events),
                    replays=sum(x["donor"] is not None for x in events),
                    decision_sha256=l.digest(result), decisions=result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan")
    parser.add_argument("root")
    parser.add_argument("board")
    parser.add_argument("--donor", nargs=2, action="append", default=[], metavar=("ROOT", "SHA256"))
    parser.add_argument("--compare", help="digest of the completed target's support packet")
    parser.add_argument("--scalar-claim", action="store_true",
                        help="Use the source-pinned one-cell specialization for misses")
    args = parser.parse_args()
    start, cpu = time.perf_counter(), time.process_time()
    runner = Replay(args.plan, args.board, scalar=args.scalar_claim)
    for folder, digest in args.donor:
        runner.add(folder, digest)
    doc = runner.run(args.root, args.compare)
    doc.update(total_s=time.perf_counter()-start, total_cpu_s=time.process_time()-cpu)
    print(json.dumps(dict(doc, sha256=l.digest(doc)), sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
