"""Check charge at every scored and returned operating point."""
import math

from haslam.excite.beliefs import Param, corners


def test_charge_corners():
    inputs = [Param("a", "I_A", 1, .1, 2, "A", "intent", ""),
              Param("a", "V_V", -8, -12, -6, "V", "intent", ""),
              Param("a", "C_sw_F", 2e-10, 1e-10, 5e-10, "F", "prior", ""),
              Param("b", "t_v_s", 1e-9, 1e-10, 2e-9, "s", "physics", "partial")]
    tv = Param("a", "t_v_s", 1.6e-9, 3e-10, 6e-8, "s", "physics", "")
    probes = []

    def inverse_time(pt):
        probes.append(pt)
        return 1 / pt["a", "t_v_s"]

    pts = corners(inputs + [tv], score=inverse_time)
    assert len(probes) == 8
    for p in probes + pts:
        assert math.isclose(p["a", "I_A"] * p["a", "t_v_s"],
                            abs(p["a", "V_V"]) * p["a", "C_sw_F"])
    assert math.isclose(pts[-1]["a", "t_v_s"], tv.lo)
    assert math.isclose(pts[-2]["a", "t_v_s"], tv.hi)
    for old, new in zip(corners(inputs)[:-2], pts[:-2]):
        assert old.items() <= new.items()
    tv.source = "intent"
    tv.lo = tv.hi = tv.typ = 2e-9
    assert all(p["a", "t_v_s"] == tv.typ for p in corners(inputs + [tv]))
