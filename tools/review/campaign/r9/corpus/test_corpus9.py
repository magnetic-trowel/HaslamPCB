# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic checks. No project archive, review editor or native CLI required."""
from copy import deepcopy
from types import SimpleNamespace as Row

import json
from pathlib import Path

import pytest

import replay9 as audit
import rank9
from identity9 import compare,contacts,distinct,fingerprint,historical,verify_history


def test_pin_partition_rename_passive_swap_and_hard_collision():
    a = {("U1","1"):"A",("U1","2"):"B",("C1","1"):"A",("C1","2"):"B",
         ("R1","1"):"A",("R1","2"):"C"}
    b = {(x[0]+"3",str(3-int(p)) if not x.startswith("U") else p):"new "+n
         for (x,p),n in a.items()}
    x,y = fingerprint(a),fingerprint(b)
    assert x["pin_groups"]!=y["pin_groups"]
    assert x["pinned_graph"]==y["pinned_graph"] and x["topology"]==y["topology"]
    with pytest.raises(ValueError,match="pinned_graph"):
        distinct(y,{"x":dict(name="old",**x)})
    b["C3","1"] = "new A"
    assert fingerprint(b)["topology"]!=x["topology"]


def test_terminal_parity_and_repeated_land_validation(tmp_path):
    xml = tmp_path/"sheet.xml"
    xml.write_text("""<export><components>
      <comp ref="J"><value>X</value><footprint>p</footprint><tstamps>j</tstamps></comp>
      <comp ref="U"><value>Y</value><footprint>q</footprint><tstamps>u</tstamps></comp>
      </components><nets><net name="S"><node ref="J" pin="1"/><node ref="U" pin="2"/>
      </net></nets></export>""")
    a,b = Row(net="A",number="1",pinfunction=""),Row(net="A",number="2",pinfunction="")
    design = Row(footprints=[Row(ref="J",value="X",lib_id="p",path="/j",pads=[a,deepcopy(a)]),
                             Row(ref="U",value="Y",lib_id="q",path="/u",pads=[b])])
    receipt = compare(xml,design)
    assert receipt["renamed_nets"]==[("S","A")] and receipt["repeated_contacts"]==[("J","1")]
    broken = deepcopy(design)
    broken.footprints[0].pads[0].net = "B"
    with pytest.raises(ValueError):
        contacts(broken)
    for key,value in (("lib_id","w"),("path","/v"),("value","different")):
        wrong = deepcopy(design)
        setattr(wrong.footprints[1],key,value)
        with pytest.raises(ValueError):
            compare(xml,wrong)
    b.net = "B"
    with pytest.raises(ValueError,match="terminal"):
        compare(xml,design)


def test_complementary_duty_and_contact_frequency_checks():
    c = dict(frequency_Hz=1e6,rise_s=5e-9,fall_s=8e-9,current_A=.5,duty=.24)
    hs = [(1e6,1e-3),(3e6,2e-3),(5e6,4e-3)]
    a,tail = audit.pulse(c,hs,799)
    b,_ = audit.pulse(dict(c,duty=1-c["duty"]),hs,799)
    assert a==pytest.approx(b) and 0<tail<a
    assert audit.pulse(dict(c,current_A=1.),hs,799)[0]==pytest.approx(4*a)
    with pytest.raises(ValueError):
        audit.pulse(c,hs[::-1],799)


def test_front_preserves_unresolved_and_mixed_signs():
    def item(name,dc,ac):
        return dict(admissible=True,contract="c",pcb_sha256=name,axes=dict(dc=dc,ac=ac),diagnostics={})
    a,b,c,d = (item("a",[1,2,3],[4,5,6]),item("b",[4,5,6],[1,2,3]),
               item("c",[2,3,4],[5,6,7]),item("d",[7,8,9],[7,8,9]))
    rows = dict(a=a,b=b,c=c,d=d)
    front = audit.front({n:n for n in rows},rows)
    assert front["robust"]==["a","b","c"] and front["median"]==["a","b"]
    assert audit.compare(a,b)["robust"]=="tradeoff"
    assert audit.compare(a,c)["robust"]=="unresolved"
    assert "unavailable" in audit.compare(a,dict(b,contract="wrong"))
    assert not audit.compare(a,dict(b,admissible=False))["eligible"]


def test_archived_and_rebuilt_history_reject_renamed_schematic(tmp_path):
    path = tmp_path/"review1/native/old.kicad_pcb"
    path.parent.mkdir(parents=True)
    path.write_text("""<eagle><drawing><board><signals>
      <signal name="A"><contactref element="C1" pad="1"/><contactref element="U1" pad="1"/></signal>
      <signal name="B"><contactref element="C1" pad="2"/><contactref element="U1" pad="2"/></signal>
      </signals></board></drawing></eagle>""")
    built = verify_history(historical(tmp_path,{"old"}),{"old"})
    archived = verify_history(json.loads(json.dumps(built)),{"old"})
    old, = archived.values()
    for refs,expected in ((("U1","C1"),"pin_groups"),(("U5","C88"),"pinned_graph")):
        case = fingerprint({(ref,str(i)):f"renamed-{i}" for ref in refs for i in (1,2)})
        for history in (built,archived):
            with pytest.raises(ValueError,match=expected):
                distinct(case,history)
    with pytest.raises(ValueError,match="digest"):
        verify_history({"broken":old},{"old"})
    with pytest.raises(ValueError,match="missing historic"):
        verify_history(built,{"absent"})


def test_frozen_history_schema():
    rows = json.loads(Path(__file__).with_name("history9.json").read_text())
    verify_history(rows,{"boost7","usb2"})
    assert len(rows)==61 and len({r["pin_groups"] for r in rows.values()})==40


def test_retry_is_explicit_and_tradeoffs_are_separate():
    def record(name,current,coupling):
        values = {"triangle_W":current,"fv_W":current,"wall_W":current,
                  "prescribed_dc_W":current,"nominal/cell_pulse_W":.002,
                  "nominal/hard_cycle_W":.001,"nominal/cell_L_nH":2.,
                  "nominal/clamped_A/fixed/FB":coupling,
                  "nominal/clamped_A/tracking/FB":coupling+.0001}
        return dict(contract="common",admissible=True,pcb_sha256=name,
                    axes={k:[v]*3 for k,v in values.items()},
                    diagnostics={"terminal_pulse_199_W":[.002]*3})
    rows = {"ordinary":record("o",.035,.0001),"retry":record("t",.01,.0002),
            "r8":record("e",.03,.0003),"r9":record("n",.02,.0004),
            "r9-experiment":record("x",.008,.00005)}
    evidence = dict(boards=rows,groups={"trial-11":{"arms":{k:k for k in rows}}},
        candidates=[dict(board="trial",seed=11,arm=k,chosen=k!="r9-experiment") for k in rows])
    g = rank9.grade(evidence,"r9",["ordinary","retry","r8","r9-experiment"])
    case = g["groups"]["trial-11"]
    assert case["vs"]["retry"]["subtotal"]=="higher"
    assert case["vs"]["ordinary"]["subtotal"]=="lower"
    assert case["vs"]["ordinary"]["robust_pareto"]=="tradeoff"
    assert case["rank"]["clamped_A/fixed/FB"]["r9"]["point"]==4
    assert case["rank"]["subtotal_W/terminal"]["r9"]["point"]==2
    assert "r9-experiment" not in case["vs"]
    rows["retry"]["contract"] = "different seed or pack"
    other = rank9.grade(evidence,"r9",["ordinary","retry"])["groups"]["trial-11"]
    assert other["rank"]=={} and "unavailable" in other["vs"]["retry"]


def test_trajectory_ranking_does_not_resolve_overlapping_bounds():
    rank = rank9.ranks({"a":[1,2,3],"b":[2,3,4],"c":[5,6,7]})
    assert rank["a"]["point"]==1 and rank["a"]["worst"]==2
    assert rank["b"]["best"]==1 and rank["b"]["worst"]==2
    assert rank["c"]["point"]==rank["c"]["best"]==3


def contract(name,dc,fixed,tracking):
    x = {"triangle_W":dc,"fv_W":dc,"wall_W":dc,"prescribed_dc_W":dc,
         "nominal/cell_pulse_W":.002,"nominal/hard_cycle_W":fixed,
         "nominal/cell_L_nH":2.,"nominal/tracking_cycle_W":tracking}
    return dict(contract="one",admissible=True,pcb_sha256=name,
                axes={k:[v]*3 for k,v in x.items()},
                diagnostics={"terminal_pulse_199_W":[.002]*3})


def test_unchanged_geometry_cannot_win_due_to_numeric_order():
    import math
    rows = {"r9":contract("a",.01,.001,.002),
            "retry":contract("b",math.nextafter(.01,1),.001,.002)}
    same = {"boards":{k:dict(strict=True,submitted_sha256=v["pcb_sha256"],
                                physical_digest="one") for k,v in rows.items()}}
    audit1 = rank9.bind_integrity({"boards":rows},same)
    new = audit1["boards"]
    assert rank9.pair(new["r9"],new["retry"])["all_subtotals"]=="equal"
    assert audit.compare(new["r9"],new["retry"])["median"]=="tie"
    assert rows["r9"]["axes"]["triangle_W"]!=rows["retry"]["axes"]["triangle_W"]
    flags = {"r9":"same","retry":"same"}
    ranking = rank9.ranks({k:u["axes"]["triangle_W"] for k,u in new.items()},flags)
    assert all(v["worst"]==1 for v in ranking.values())
    same["boards"]["retry"]["submitted_sha256"] = "wrong"
    with pytest.raises(ValueError,match="receipt mismatch"):
        rank9.bind_integrity({"boards":rows},same)


def test_unknown_bootstrap_response_can_reverse_a_default():
    import selection9
    a,b = contract("x",.01,.001,.005),contract("y",.011,.001,.002)
    pool = {"r9":dict(automatic=True,chosen=True,family="one",state="eligible",code="x"),
            "r9-trial":dict(automatic=False,chosen=False,family="two",state="eligible",code="y")}
    gate = selection9.compare_pool(pool,{"x":a,"y":b},{"x":"shape-x","y":"shape-y"})
    result = gate["automatic"]["vs"]["r9-trial"]
    assert result["subtotal"]=="lower" and result["tracking_subtotal"]=="higher"
    assert result["all_subtotals"]=="reversal"
    assert result["robust_pareto"]=="tradeoff"
    pool["r9-trial"]["state"]="pending"
    gap = selection9.compare_pool(pool,{"x":a},{"x":"shape-x"})
    assert gap["missing"]==["r9-trial"] and not gap["selected"]["vs"]


def test_frozen_replay_rejects_replaced_rule_and_start(tmp_path):
    import selection9
    from hashlib import sha256
    pcb = tmp_path/"board.kicad_pcb"
    pro = pcb.with_suffix(".kicad_pro")
    pcb.write_bytes(b"hello")
    pro.write_bytes(b"rules")
    code = sha256(pcb.read_bytes()).hexdigest()
    files = {".kicad_pcb":code,".kicad_pro":sha256(pro.read_bytes()).hexdigest()}
    row = dict(id="input",files=files)
    assert selection9.receipt(row,pcb,files,code)==("parent",True,None)
    with pytest.raises(ValueError,match="different input"):
        selection9.receipt(row,pcb,dict(files,unseen=1),code)
    pro.write_bytes(b"changed")
    with pytest.raises(ValueError,match="sidecar changed"):
        selection9.receipt(row,pcb,files,code)


def test_recheck_reuses_only_exact_frozen_payload_and_sidecars():
    import selection9
    old = [dict(board="example",seed=1,id=i,data="frozen",arm=arm,chosen=(i=="a"),
                automatic=(i=="a"),files={".kicad_pcb":i,".kicad_pro":"rules"})
           for arm,i in (("r9","a"),("r9-trial-b","b"))]
    new = [dict(x,arm=arm,chosen=arm=="r9") for x,arm in zip(old,("r9-trial-a","r9"))]
    rows = [dict(z,code="evidence-"+z["id"],pcb_sha256=z["id"]) for z in old]
    original = {"candidates":rows}
    def check(other):
        return selection9.replay(original,old,other,["example-1"],["r9"])
    revised,changes = check(new)
    assert revised["groups"]["example-1"]["arms"]["r9"]=="evidence-b"
    assert not revised["candidates"][1]["automatic"] and revised["candidates"][1]["chosen"]
    assert original["candidates"][0]["arm"]=="r9" and len(changes)==2
    with pytest.raises(ValueError,match="trial set"):
        check(new[:1])
    with pytest.raises(ValueError,match="duplicate trial"):
        check(new+new)
    altered = deepcopy(new)
    altered[1]["files"][".kicad_pro"]="other rules"
    with pytest.raises(ValueError,match="rules changed"):
        check(altered)


def test_independent_screen_inflates_canceling_mesh_terms():
    import selection9
    cells = {"probe_W":[6.,6.],"loss_W/G":[1.,5.],"loss_W/A":[5.,1.],
             "pulse_W/S":[1.,2.],"charge_W/S":[2.,1.],"layout_W":[9.,9.],
             "coupled_pF/S/~1FB":[2.,3.]}
    ranges = selection9.estimates({"samples":cells})
    assert ranges["dc"]==[2.,6.,10.] and ranges["layout"]==[4.,9.,14.]
    assert ranges["clamped_A/fixed//FB"]==[2.,2.5,3.]
    evidence = {"eligible":True,"same_copper":False,"axes":{
        "subtotal_W/terminal":{"envelope":"higher"},
        "subtotal_W/drill_wall":{"envelope":"lower"},
        "clamped_A/fixed//FB":{"envelope":"lower"}}}
    x = {"screen":{"ranges":ranges}}
    y = {"screen":{"ranges":{"layout":[18.,19.,20.],"clamped_A/fixed//FB":[5.,6.,7.]}}}
    result = selection9.expectation(x,y,evidence)
    assert result["layout"]["status"]=="inconclusive"
    assert result["layout"]["independent"]=="method reversal"
    assert result["clamped_A/fixed//FB"]["status"]=="agree"


def test_tail_stress_replays_official_model_and_distinguishes_flat_continuation():
    import tails9
    for values in (((1e6,1.),(3e6,1.1),(5e6,1.2)),((1e6,1.),(3e6,1.),(5e6,1.))):
        q = dict(frequency_Hz=1e6,rise_s=5e-9,fall_s=8e-9,current_A=1.5,duty=.35)
        actual,outside,slope = tails9.spectrum(q,values,199)
        wanted,extra = audit.pulse(q,values,199)
        assert actual[tails9.OFFICIAL]==pytest.approx(wanted,rel=1e-12)
        assert outside==pytest.approx(extra/wanted,rel=1e-12)
        assert actual["log","constant"]<wanted
        if values[-1][1]==1.:
            assert slope==0. and actual["log","last_slope"]==actual["linear","constant"]
        else:
            assert actual["log","constant"]<actual["log","last_slope"]<wanted
            assert actual["log","skin"]!=actual["linear","skin"]
