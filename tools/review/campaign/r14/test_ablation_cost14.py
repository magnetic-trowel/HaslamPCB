# SPDX-License-Identifier: GPL-3.0-or-later
from ablation_cost14 import collapse


def test_interrupted_and_timed_slots_cannot_bury_a_good_first_result():
    restored=dict(valid=True,recovered=True,timeout=False)
    timed=dict(valid=False,recovered=False,timeout=True)
    good=dict(valid=True,recovered=False,timeout=False)
    assert collapse([restored])==(True,False,True)
    assert collapse([timed])==(False,False,True)
    assert collapse([restored,timed])==(True,False,True)
    assert collapse([good,timed])==(True,True,True)
    assert collapse([good,restored])==(True,True,True)
