# SPDX-License-Identifier: GPL-3.0-or-later
"""Check native and model receipt attribution independently of the field judge."""
from run18 import CONTROL, SEEDS, read, sha


def equal_pose(a,b):
    """Absolute coordinates and orientation modulo full turns, without tolerance."""
    return a.keys()==b.keys() and all(
        x[:2]==b[k][:2] and (x[2]-b[k][2])%360==0 for k,x in a.items())


def check(root,digest):
    summary=read(root/"primary.json")
    # Skip files hold just the board, seed and reason. A common refusal
    # produces identical content in two distinct slots, neither owns a route.
    by_hash={}
    for event in summary["trials"]:
        h=event["result_sha256"]
        if event["trial"] in {"no measured fit loss","missing drawing"}:
            path=root/"runs"/event["case"]/(event["slot"]+".skip")
            if not path.is_file() or sha(path)!=h or event.get("board_sha256"):
                raise ValueError("invalid skipped opportunity")
            continue
        if h in by_hash:
            raise ValueError("duplicate active receipt")
        by_hash[h]=event
    sessions={(m["key"],m["kind"]):m for m in summary["sessions"]}
    trials={(t["case"],t["slot"]):t for t in summary["trials"]}
    cases=set(read(root/"common/inputs.json"))
    if len(sessions)!=20 or len(trials)!=60 or len(summary['trials'])!=60 or len(cases)!=10:
        raise ValueError("unexpected sample")
    for case in sorted(cases):
        board,s=case.split("-")
        if int(s) not in SEEDS:
            raise ValueError("wrong seed")
        for arm,first,second,wheel in (("literal","raw","retry",None),("R19","fit","hybrid",CONTROL),
                                        ("R20","capacity","capacity2",digest)):
            for i,slot in enumerate((first,second)):
                packet=trials[case,slot]
                call="common" if i==0 else slot
                model=sessions[case,call] if slot not in ("hybrid","capacity2") else dict(
                    summed_s=0,input_tokens=0,cached=0,output_tokens=0,failed=False)
                submission=root/"runs"/case/slot
                result=submission/"result.json"
                owner=packet
                checked=set()
                while owner.get("shared_trial_sha256"):
                    key=owner["shared_trial_sha256"]
                    if key in checked:
                        raise ValueError("cyclic owner")
                    checked.add(key)
                    owner=by_hash[key]
                if owner["case"]!=case or owner.get("board_sha256")!=packet.get("board_sha256"):
                    raise ValueError("different source or board")
                if packet["result_sha256"]!=sha(result if result.is_file() else submission.with_suffix(".skip")):
                    raise ValueError("changed trial")
                if packet.get("planner_sha256") not in (None,wheel):
                    raise ValueError("wrong wheel")
                requested=root/call/"jobs"/case/"pose.json"
                if slot in ("hybrid","capacity2"):
                    requested=submission.with_suffix(".json")
                decision=submission/"decision.json"
                same=None
                if requested.exists() and decision.exists():
                    same=equal_pose(read(requested)["requested"],read(decision)["place"])
                yield dict(board=board,seed=s,arm=arm,slot=slot,turn=i+1,
                           owner=owner["slot"],board_sha=packet.get("board_sha256"),
                           status=packet["trial"],error=packet.get("failed_stage"),
                           native_stop=packet.get("native_stop"),matches_requested_pose=same,
                           wall_s=packet["total_s"],cpu_s=packet.get("cpu_s"),
                           shared_s=packet.get("shared_s"),shared_cpu_s=packet.get("shared_cpu_s"),
                           peak_stage_KiB=packet["peak_KiB"],model_source=call if slot not in ("hybrid","capacity2") else "none",
                           parent_slot="fit" if i else None,parent_sha=trials[case,"fit"].get("board_sha256") if i else None,
                           model_s=model["summed_s"],input_tokens=model["input_tokens"],
                           cached_input=model["cached"],output_tokens=model["output_tokens"],
                           model_failed=model["failed"])
