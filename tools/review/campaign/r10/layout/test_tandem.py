# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent ideal-sheet and placement controls for the developer experiment."""
import math

import numpy as np
import pytest
from scipy.fft import dctn, idctn

from lane import interval
from sheet import transfer
from tandem import path, trace_cost, tree


def finite_volume(width, height, contacts, pitch):
    """Conservative, cell-centred isolated sheet. Pin-centred test points."""
    n, m = round(width/pitch), round(height/pitch)
    sites = [(int(x/pitch),int(y/pitch)) for x,y,_ in contacts]
    load = np.zeros((n,m))
    for sign,index in zip((1,-1), sites[:2]):
        load[index] += sign
    eigen = 4*(np.sin(np.pi*np.arange(n)/(2*n))[:,None]**2
               + np.sin(np.pi*np.arange(m)/(2*m))[None,:]**2)
    eigen[0,0] = 1.
    voltage = idctn(dctn(load,norm="ortho")/eigen,norm="ortho")
    return voltage[sites[2]]-voltage[sites[3]]


parametrize = pytest.mark.parametrize


@parametrize("width,height", [(8.,8.),(23.,7.),(8.,13.)])
def test_neumann_sheet_converges_to_independent_cell_network(width,height):
    # Successive odd refinements keep each point on a cell centre.
    contacts = [(1.25,.75,.25),(width-.75,height-.75,.25),
                (1.25,height-1.25,.25),(width-2.25,.75,.25)]
    expected = transfer(*contacts,(0.,0.,width,height))
    errors = [abs(finite_volume(width,height,contacts,p)-expected)
              for p in (.5,.5/3,.5/9)]
    assert errors[0]>errors[1]>errors[2]
    assert errors[2]<.0001


def test_signed_reciprocal_response_and_finite_contact_guard():
    a,b,c,d = (1.,1.,.1),(1.,4.,.2),(2.,1.,.1),(2.,4.,.2)
    bounds = (0.,0.,4.,6.)
    response = transfer(a,b,c,d,bounds)
    assert response>0
    assert transfer(c,d,a,b,bounds)==pytest.approx(response)
    assert transfer(a,b,d,c,bounds)==pytest.approx(-response)
    assert transfer(a,b,c,c,bounds)==pytest.approx(0.)
    assert math.isfinite(transfer(a,b,a,b,bounds))
    with pytest.raises(ValueError):
        transfer((1.,1.,0.),b,a,b,bounds)
    with pytest.raises(ValueError):
        transfer(a,b,c,d,(0.,2.,4.,6.))


def test_tree_uses_shared_current_once_and_unloaded_tap():
    edges = tree(dict(A=(0,0), B=(1,0), C=(3,0), D=(1,1)))
    assert path(edges,"D","C")==["D","B","C"]
    assert trace_cost(edges,{"A":3.,"C":-1.,"D":-2.},.5)==(9.+2.+4.)/.5
    with pytest.raises(ValueError):
        trace_cost(edges,{},0.)


def test_necessary_limit_handles_stationary_contacts_and_disjoint_intervals():
    lo,hi,_ = interval(-10.,10.,[(1.,4.)],2.,7.)
    assert (lo,hi)==pytest.approx((-2.,4.))
    assert interval(lo,hi,[(7.,0.)],1.,3.) is None
    lo,hi,_ = interval(-1.,10.,[(1.,0.),(3.,0.)],0.,2.)
    assert (lo,hi)==pytest.approx((1.,3.))
