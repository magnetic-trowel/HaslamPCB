# SPDX-License-Identifier: GPL-3.0-or-later
"""Predeclared R21 comparisons. Menu opportunity and a chosen board are separate."""
from itertools import combinations

BOARDS = ("camera", "edge", "socket", "video")
SEEDS = (41843, 79357)
PARENTS = ("retry", "capacity2", "hybrid")
ROLES = ("combined", "balanced", "guarded", "local")
ARMS = tuple(label for parent in PARENTS for label in (parent, *(parent + r for r in ROLES)))


FAMILIES = {p: (p, *(p + k for k in ROLES)) for p in PARENTS}
LEGACY = {p: FAMILIES[p][:-1] for p in PARENTS}
POOLS = {
    "human": ("human",), "Astra": ("retry",), "R20_raw": ("hybrid",),
    "R21_raw": ("capacity2",), "R20": LEGACY["hybrid"], "R21": FAMILIES["capacity2"],
    "R21_prior_edits": LEGACY["capacity2"], "Astra_prior_edits": LEGACY["retry"],
    "joint": ARMS, "joint_prior_edits": sum(LEGACY.values(), ()),
    "all": ("human", *ARMS), **FAMILIES,
}
MENU_PAIRS = (
    ("R21", "R20"), ("R21", "hybrid"), ("R21", "retry"),
    ("R21", "Astra"), ("R21", "human"),
    ("R21_prior_edits", "R20"), ("R21_prior_edits", "Astra_prior_edits"),
    ("R20", "Astra_prior_edits"), ("R20", "human"), ("R20", "Astra"),
    ("R21_raw", "R20_raw"), ("R21_raw", "Astra"), ("R20_raw", "Astra"),
    ("R21", "R21_prior_edits"), ("hybrid", "R20"), ("retry", "Astra_prior_edits"),
    ("hybrid", "retry"), ("retry", "Astra"), ("hybrid", "human"), ("retry", "human"),
    ("joint", "R21"), ("joint", "R20"), ("joint", "Astra"), ("joint", "human"),
    ("joint", "joint_prior_edits"), ("joint", "retry"), ("joint", "hybrid"),
)
OWN = tuple((p, p + r) for p in PARENTS for r in ROLES)
SIBLINGS = tuple((p + x, p + y) for p in PARENTS for x, y in combinations(ROLES, 2))
HUMAN = tuple(("human", k) for k in ARMS)
MATCHED = tuple((a + op, b + op) for a,b in (("retry","capacity2"),("retry","hybrid"),("hybrid","capacity2"))
                for op in ("", *ROLES))
# Every possible pair is available to audit decisions sealed on a native menu.
COMPARISONS = HUMAN + tuple(combinations(ARMS, 2))
