"""A one-net routing class has no own pair in the plan: its own DSN rule (which gives its vias
their clearance class in Freerouting) holds the strictest of its real requirements, per layer
and type, never a constant."""
from types import SimpleNamespace

from haslam.route.constraints import ObstacleClass
from haslam.route.translate import own_rule

CU = ["F.Cu", "B.Cu"]


def _plan():
    matrix = {
        ("A", "B", "F.Cu"): (0.15, 0.15, 0.15),
        ("A", "B", "B.Cu"): (0.15, 0.16, 0.17),
        ("B", "C", "F.Cu"): (0.3, 0.3, 0.3),      # does not involve A
        ("C", "C", "F.Cu"): (0.3, 0.3, 0.3),
    }
    pins = ObstacleClass("pin0", {("A", "F.Cu"): (0.18, 0.15), ("C", "F.Cu"): (0.4, 0.4)})
    return SimpleNamespace(matrix=matrix, obstacle_classes={"pin0": pins})


def test_the_strictest_real_requirement_per_layer_and_type():
    r = own_rule(_plan(), "A", CU)
    assert r["F.Cu"] == (0.18, 0.15, 0.15)
    assert r["B.Cu"] == (0.15, 0.16, 0.17)


def test_a_layer_without_a_requirement_takes_the_class_s_strictest():
    p = _plan()
    del p.matrix[("A", "B", "B.Cu")]
    assert own_rule(p, "A", CU)["B.Cu"] == (0.18, 0.15, 0.15)


def test_no_requirement_at_all_gives_no_clearance():
    assert own_rule(_plan(), "Z", CU) is None
