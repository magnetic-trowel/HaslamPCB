# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Adapter from a selected power recipe to the normal schematic and intent IR."""
import json
import os
from pathlib import Path

from .ir import DesignError


def wire(block, cards, vin, vout, gnd, recipe, facts):
    path = recipe or os.getenv("HASLAM_POWER_RECIPE")
    if not path:
        raise DesignError("run pipeline.py DESIGN_DIR power and build through the pipeline")
    data = json.loads(Path(path).read_text(encoding="utf8"))
    if data.get("schema") != "haslam.converter/1":
        raise DesignError("unknown converter recipe")
    rails = dict(VIN=block.find_net(vin), OUT=block.find_net(vout), GND=block.find_net(gnd))
    if len({id(n) for n in rails.values()}) != 3 or any(n.block for n in rails.values()):
        raise DesignError("converter needs three distinct global rails")
    parts = data["parts"]
    anchor = parts["U1"]["ref"]
    for name, item in parts.items():
        value = item["value"]
        card = cards.get(value)
        if (not card or not card.mpn or card.dnp or not card.on_board or not card.in_bom
                or (card.mpn != value and not (name == "R1" and card.value == value))):
            raise DesignError(f"need a matching PartDef for {item['ref']} ({value})")
    for item in parts.values():
        connections = {}
        for pad in item["pads"]:
            role = pad["net"]
            if role not in rails:
                rails[role] = block.net(f"{anchor}_{role}", kind="switching" if role == "SW" else "signal")
            connections[pad["number"]] = rails[role]
        block.wire(cards[item["value"]], item["ref"], connections)

    profile = data["profile"]
    currents = [row["mA"] / 1000 for row in profile["loads"]]
    mean = sum(i * row["fraction"] for i, row in zip(currents, profile["loads"]))
    facts.setdefault("why", f"{parts['U1']['value']} selected for the power.json load profile")
    facts.setdefault("source", data["source"])
    if data["clock_MHz"]:
        facts.setdefault("f_sw_Hz", data["clock_MHz"] * 1e6)
    return block.design.converter(anchor, "buck", vin=rails["VIN"].name, vout=rails["OUT"].name,
                                  v_in=profile["vin_V"], v_out=profile["vout_V"],
                                  i_out=(min(currents), mean, max(currents)), **facts)
