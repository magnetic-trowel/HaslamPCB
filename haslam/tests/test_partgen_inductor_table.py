# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The table and curve readers behind tools/parts/partgen_inductor_table.py, on small made-up inputs."""
import math
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).parents[2]/'tools'/'parts'
if not TOOLS.is_dir():
    pytest.skip('tools/parts is not in this tree',allow_module_level=True)
sys.path.insert(0,str(TOOLS))

import partgen_inductor_table as table       # noqa: E402
import seriesfig                             # noqa: E402
import sheetfigs                             # noqa: E402

SHEET = dict(series='X10',name=r'X10-(?P<code>\d+R\d|\d{3})(?P<tol>[KM])(?=\s)',tol=dict(K=10,M=20),cols=['L','dcr.typ','dcr.max','isat.typ','?srf.min'],unit=dict(dcr=1e3,amp=1e-3))


def test_rows_reads_units_and_tolerance():
    got,odd = table.rows(SHEET,['X10-101M  100  0.30  0.36  450  2.1\nX10-4R7K  4.7  0.02  0.03  2100  -\n'])
    assert not odd
    (name,_,page,row),(_,_,_,small) = got
    assert (name,page,row['L'],row['tol']) == ('X10-101M',1,100.,20)
    assert row['dcr_mohm'] == dict(typ=300.,max=360.) and row['isat_A'] == dict(typ=.45) and row['srf_MHz'] == dict(min=2.1)
    assert small['tol'] == 10 and 'srf_MHz' not in small


def test_rows_reports_what_it_leaves_out():
    got,odd = table.rows(SHEET,['X10-101M  100  0.30  0.36  450\nX10-221M  330  0.3  0.4  300  1\nX10-331M  330  0.3  0.4  300  1\nX10-331M  330  0.3  0.4  290  1\n'])
    assert [g[0] for g in got] == ['X10-331M']
    said = [t for _,t in odd]
    assert len(said)==3 and 'name says 220' in said[1] and 'second row differs' in said[2]


def test_the_label_decides_which_part_a_curve_belongs_to():
    parts = {'a':10.,'b':680.,'c':820.,'d':1000.,'e':1200.}
    curves = [[(0,767.),(1,500)],[(0,1173.),(1,776)],[(0,10.3),(1,8)]]
    out,bad = seriesfig.assign(curves,(10,680,1000),parts)
    assert not bad and {n:c[0][1] for n,c in out.items()} == {'a':10.3,'b':767.,'d':1173.}       # not the parts of 820 and 1200, whose values are nearer
    out,bad = seriesfig.assign(curves,(10,680,1000),{k:v for k,v in parts.items() if k!='b'})
    assert set(out) == {'a','d'} and bad == ['0 parts of 680 µH']


def test_a_figure_that_does_not_fit_its_labels_is_refused():
    curves = [[(0,10.),(1,8)],[(0,300.),(1,80)]]
    assert seriesfig.assign(curves,(10,100,1000),{})[0] == {} and '2 curves, 3 labels' in seriesfig.assign(curves,(10,100,1000),{})[1][0]
    out,bad = seriesfig.assign(curves+[[(0,330.),(1,80)]],(10,100,330),{'a':10.,'b':100.,'c':330.})
    assert not out and 'nearer to another label' in bad[0]


def test_the_higher_inductance_is_the_hotter_part():
    hot,cool = [(0,0),(1,20),(2,60)],[(0,0),(1,5),(4,50)]
    out,bad = seriesfig.assign([hot,cool],(10,100),{'low':10.,'high':100.},heat=True)
    assert not bad and out == {'low':cool,'high':hot}


def test_a_piece_drawn_as_the_outline_of_a_round_ended_line_has_a_middle_line():
    n = 16
    cap = lambda cx,a:[(cx+.5*math.cos(a+math.pi*i/n),5+.5*math.sin(a+math.pi*i/n)) for i in range(n+1)]
    outline = cap(10,-math.pi/2)+cap(0,math.pi/2)
    (x0,y0),(x1,y1) = seriesfig._capsule(outline+outline[:1],1.)
    assert max(abs(x0),abs(x1-10))<.05 and max(abs(y0-5),abs(y1-5))<.02
    assert seriesfig._capsule([(i,i*i/10) for i in range(30)],1.) is None


def test_the_grid_lines_calibrate_the_axis_and_not_the_frame():
    lines = [50*math.log10(m)+50*k for k in range(3) for m in range(1,10)]+[150]         # 1 to 1000 on 150 points
    lo,hi = seriesfig.calibrated(('log',1,1000),lines,-1.5,150.5)
    assert abs(lo)<1e-6 and abs(hi-150)<1e-6
    lo,hi = seriesfig.calibrated(('lin',0,6),[0,10,20,30,40,50,60],-.5,60)
    assert abs(lo)<1e-6 and abs(hi-60)<1e-6
    with pytest.raises(ValueError):             # the frame is not the declared axis
        seriesfig.calibrated(('log',1,1000),lines,-10,150)
    with pytest.raises(ValueError):             # nor are the lines
        seriesfig.calibrated(('log',1,1000),[0,30,60,90,120,150],0,150)


def test_touching_digits_are_one_label():
    words = [(1.,5.,'1',0.,2.),(3.,5.,'2',2.,4.),(9.,5.,'24',8.,12.),(9.,9.,'3',12.,14.)]
    assert [w[2] for w in sheetfigs._whole(words)] == ['12','24','3']


def test_spread_keeps_ends_steps_changes_and_named_parts():
    values = [round(m*10.**d,6) for d in range(4) for m in (1,1.2,1.5,1.8,2.2,2.7,3.3,3.9,4.7,5.6,6.8,8.2)][3:-2]
    rows = [(f'X-{v:g}',None,1,dict(L=v,tol=20 if v<500 else 10)) for v in values]
    of = lambda **k:{r[3]['L'] for r in table.spread(rows,**k)}
    plain = of()
    assert plain == {1.8,2.2,4.7,10,22,47,100,220,470,1000,2200,4700,5600}
    assert of(state=lambda r:r[3]['tol']) == plain|{560.}           # 470 and 560 stand on the two sides of the change
    assert of(named={'X-390'}) == plain|{390.}
    assert table.spread(rows[:8]) == rows[:8]
    assert [r[3]['L'] for r in table.spread(rows[:12])] == [1.8,2.2,3.3,4.7,6.8,10,15]        # E3 would leave five
    assert len(table.spread(rows+[('Y-100',None,1,dict(L=100.,tol=5))])) == len(plain)          # one record per value


def test_heating_shows_a_wrong_unit():
    row = lambda dcr:dict(rated_current_A=dict(max=1.05),dcr_mohm=dict(max=dcr))
    assert 100<table.heating((4.5,3.3,2.9),row(200.))<1000 and table.heating((4.5,3.3,2.9),row(.2))<1


def test_a_picture_on_a_page_is_found_where_it_stands():
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"><defs><image id="a" width="400" height="200"/><g id="b"><use xlink:href="#a" transform="matrix(0.5,0,0,0.5,10,0)"/></g>'
           '</defs><g transform="matrix(1,0,0,1,50,100)"><use xlink:href="#b"/></g></svg>')
    assert sheetfigs._pictures(svg) == [(60.,100.,260.,200.)]          # and not the one that <defs> only defines
