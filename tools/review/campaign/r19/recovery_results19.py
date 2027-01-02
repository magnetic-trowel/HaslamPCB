# SPDX-License-Identifier: GPL-3.0-or-later
"""Read back the separate Dimmer recovery without changing any primary evidence."""
from argparse import ArgumentParser
from pathlib import Path

from copper_results19 import (assessments, cohort, csv_rows, key, opportunities, trials, write)
from copper_visual19 import Sheet, full_menu, hero, paint
from copper19 import SEEDS, TREATMENT, check, read, stamp, verify_plan
from recovery_copper19 import BOARD, STUDY, home, registration


REGISTRATION = "b989e2ad2f18e16ff436fc34ac6b16b9b4a340e3e6f239ad176e7dc34c3db58d"
BINDINGS = "0b1a7fa79ce2c6492ee3e691875be01063156288c9778c387891ef78e1081f21"


def verified(root):
    folder = home(root)
    portfolio = folder / "portfolios"
    check(stamp(folder / "dimmer.registration.json") == REGISTRATION and
          stamp(portfolio / "bindings.json") == BINDINGS, "changed supplemental experiment")
    records, submissions, token = registration(root)
    check(token == REGISTRATION, "different recovery record")
    slots = {}
    for seed in SEEDS:
        work = portfolio / f"{BOARD}-{seed}"
        check(read(portfolio / "bindings.json")[work.name] == stamp(work / "binding.json"),
              "changed supplemental menu")
        binding = read(work / "binding.json")
        check(binding["registration_sha256"] == token and binding["wheel"] == TREATMENT
              and binding["seed"] == seed and binding["board"] == BOARD
              and all(binding[k + "_sha256"] == stamp(work / (k + ".json"))
                      for k in ("portfolio", "proof", "aliases", "charge")), "changed recovery inputs")
        mapping = read(work / "aliases.json")
        check(set(read(work / "portfolio.json")["boards"]) == set(mapping.values()),
              "missing supplemental choices")
        for item in read(work / "proof.json"):
            slots[seed, item["name"]] = dict(item, representative=mapping.get(item["name"]))
    assignments = {key(r): r for r in records}
    check(set(assignments) == set(slots), "incomplete recovery roster")
    return assignments, submissions, slots


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("exports", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    root = args.root.resolve()
    verify_plan(root)
    assigned, submissions, slots = verified(root)
    refs = cohort(root, BOARD, assigned, submissions, slots, STUDY)
    roster, data, winners, comparisons = [], [], [], []
    for seed in SEEDS:
        roster.extend(trials(home(root) / "work", BOARD, seed, assigned, refs, slots))
        data.extend(assessments(BOARD, seed, assigned, refs))
        single, pairs = opportunities(BOARD, seed, refs)
        winners.extend(single)
        comparisons.extend(pairs)
    args.out.mkdir(exist_ok=True, parents=True)
    for name, rows in (("trials", roster), ("fields", data), ("leaders", winners), ("menus", comparisons)):
        write(args.out / ("copper-" + name + ".csv"), rows)
    for seed in SEEDS:
        sheet = Sheet(args.exports, *(csv_rows(args.out / ("copper-" + name + ".csv"))
                       for name in ("trials", "fields", "leaders")), BOARD, seed, STUDY)
        paint(hero(sheet), args.out / f"{BOARD}-{seed}-loss.svg")
        paint(full_menu(sheet), args.out / f"{BOARD}-{seed}.svg")
        print("recovery", seed, sheet.preferred("R19"), "vs original",
              next(r["independent"] for r in comparisons if r["axis"] == "dc_W" and r["seed"] == seed
                   and r["left"] == "R19" and r["right"] == "human"))


if __name__ == "__main__":
    main()
