# SPDX-License-Identifier: GPL-3.0-or-later
"""One-shot version of the direct drawing treatment. Each branch pays once for CAD."""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from shutil import copyfile
from subprocess import CalledProcessError

from bridge import Stages
from draw10 import shape
from experiment9 import PCB, files, read, restore, save, sha
from haslam.review.checks import protected
from haslam.review.dc import Snapshot
from ink10 import trial, literal
from pilot import inputs, verify
from smartpen10 import Assist


def request(fixture, origin, seed):
    """Explicit experiment permissions. These are *not* user defaults."""
    session = read(origin/"session.json")
    if not session.get("drawing") or sha(origin/"drawing.json")!=session["drawing"]:
        raise ValueError("missing or invalid drawing")
    proposal = shape(read(origin/"drawing.json"),read(origin/"problem.json"))
    board = Snapshot(fixture/"start.kicad_pcb")
    loads,checks,fixed,drive = inputs(fixture)
    layout = dict(requested=proposal["requested"],fixed=fixed,drive=drive,seed=seed)
    paths = {k:proposal[k] for k in ("traces","vias","pours")}
    keep = set(protected(checks))
    if any(not isinstance(r,list) or not r or not isinstance(r[0],str)
           for rows in paths.values() for r in rows):
        raise ValueError("each drawing row must start with a net name")
    all_nets = {r[0] for rows in paths.values() for r in rows}
    tracks = {t[0] for t in paths["traces"]}-keep
    holes = {v[0] for v in paths["vias"]}-keep
    minimum = board.board.rules.track_min
    bad = {t[0] for t in paths["traces"] if len(t)<5 or type(t[2]) not in (int,float) or t[2]<minimum}
    paths.update(steer=sorted(tracks),reseat=sorted(holes),route_sensitive=sorted(keep&all_nets),
                 minimum_mm={k:minimum for k in sorted(tracks-bad) if minimum>0})
    return proposal,dict(layout=layout,paths=paths,fit=True),loads,checks


class OnePass(Assist):
    def stage(self,fixture,job,directory,record):
        proposal,spec,loads,checks = request(fixture,job,record["seed"])
        source = fixture/"start.kicad_pcb"
        blank = directory/source.name
        copyfile(source,blank)
        restore(source,blank)
        for k,v in (("draft",spec),("loads",loads),("checks",checks)):
            save(directory/(k+".json"),v)
        record["stages"] = {}
        runner = Stages(directory,record,self.python)
        try:
            r = runner.reviewer("draft",[blank.name,"--draft","draft.json","--loads","loads.json",
                "--checks","checks.json","--stage","drawn"],output="draft-result.json",accept=(0,1))
        except CalledProcessError as exc:
            if exc.returncode!=2:
                raise
            # Invalid spec. Re-parse with the common editor for a safe witness.
            # No additional native evaluation or geometry is provided.
            r = dict(staged=False,step="Editor could not authorize this proposal.")
            record["editor_error"] = sha(directory/"draft.log")
        else:
            if (r.get("parent_sha256")!=record["start_sha256"] or
                    r.get("inputs")!=dict(spec=spec,loads=loads,checks=checks,intent=None)):
                raise RuntimeError("unbound drawing")
        if not r["staged"]:
            notes = dict(literal=True,screen=r["step"],conflicts=r.get("conflicts",[])[:3],
                         blocked_paths=r.get("initial",{}).get("conflicts",[])[:3])
            if "connectivity" in r:
                notes["screen_splits"] = r["connectivity"]["split_without_plane"]
            save(directory/"observations.json",notes)
            record["option"]="fallback"
            _,attempt = literal(fixture,job,directory)
            return attempt
        child = directory/"drawn"/PCB
        if (sha(child)!=r["board_sha256"] or files(child)!=dict(files(source),**{".kicad_pcb":sha(child)})):
            raise ValueError("draft file identity mismatch")
        moved = r["place"]
        verify(Snapshot(source),Snapshot(child),moved)
        copyfile(child,directory/PCB)
        record.update(option=r["variant"],placement=r["placement"])
        notes = {}
        if r["placement"]!="exact":
            notes["fitted"]=moved
        if r["changes"]:
            notes["drawing_changes"]=dict(flattened_segments_indexed_from_zero=r["changes"],
                reason="These corrections fit physical space. Verify electrical adequacy.")
        if r.get("silkscreen"):
            notes["legend"]=r["silkscreen"]
        save(directory/"observations.json",notes)
        save(directory/"geometry.json",r["geometry"])
        return dict(proposal,requested=moved)


if __name__=="__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("work",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("--python",type=Path,required=True)
    p.add_argument("--workers",type=int,default=2)
    p.add_argument("--keys",nargs="+")
    a = p.parse_args()
    jobs = read(a.work/"inputs.json")
    def run(key):
        trial(a.work/"jobs"/key, a.out/key, key, jobs[key], assist=OnePass(a.python))
    with ThreadPoolExecutor(a.workers) as pool:
        list(pool.map(run,a.keys or jobs.keys()))
