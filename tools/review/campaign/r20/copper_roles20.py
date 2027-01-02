# SPDX-License-Identifier: GPL-3.0-or-later
"""Predeclared copper comparisons. Keep the literal retry and its downstream family separate."""
from itertools import combinations


BOARDS = ("atten", "balancer", "indicators", "modem", "radio")
SEEDS = (37217, 81533)
PARENTS = ("fit", "retry", "hybrid", "capacity2")
ROLES = ("combined", "balanced", "guarded")
FAMILIES = {p: (p, *(p + k for k in ROLES)) for p in PARENTS}
ARMS = sum(FAMILIES.values(), ())
LEGACY = {p: FAMILIES[p][:3] for p in PARENTS}
POOLS = {
    "human": ("human",), "Astra": ("retry",),
    "R19": sum((LEGACY[p] for p in ("fit", "retry", "hybrid")), ()),
    "R19_guarded": sum((FAMILIES[p] for p in ("fit", "retry", "hybrid")), ()),
    "R20_prior_edits": sum(LEGACY.values(), ()),
    "R20": ARMS, "all": ("human", *ARMS),
    "Astra_prior_edits": LEGACY["retry"], "R19_revision": LEGACY["hybrid"],
    "R20_revision": LEGACY["capacity2"], **FAMILIES,
}
MENU_PAIRS = (
    ("R20", "R19"), ("R20", "R19_guarded"), ("R20", "R20_prior_edits"),
    ("R20", "human"), ("R20", "Astra"), ("R20", "Astra_prior_edits"),
    ("R19", "human"), ("R19", "Astra"), ("R19", "Astra_prior_edits"), ("R19", "retry"),
    ("R19_guarded", "R19"), ("R20_prior_edits", "R19"),
    ("R20_revision", "R19_revision"), ("R19_revision", "Astra_prior_edits"),
    ("R20_revision", "Astra_prior_edits"),
    *(("R20", p) for p in PARENTS),
    *((p, "human") for p in PARENTS),
    *((p, "Astra") for p in PARENTS),
    *((p, "retry") for p in PARENTS if p != "retry"),
    ("hybrid", "fit"), ("capacity2", "fit"), ("capacity2", "hybrid"))
OWN = tuple((p, p + r) for p in PARENTS for r in ROLES)
SIBLINGS = tuple((p + x, p + y) for p in PARENTS for x, y in combinations(ROLES, 2))
HUMAN = tuple(("human", k) for k in ARMS)
LITERAL = tuple(("retry", k) for k in ARMS if k not in FAMILIES["retry"])
COMPARISONS = OWN + SIBLINGS + HUMAN + LITERAL
