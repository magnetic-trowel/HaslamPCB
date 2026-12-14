# SPDX-License-Identifier: GPL-3.0-or-later
"""Plot a private exploration trajectory. Requires matplotlib."""

import argparse
import json
from pathlib import Path


def verify_replay(original, replay):
    """Compare decisions, excluding machine-dependent timers and memory."""
    for key in ("config", "context", "root"):
        if original[key] != replay[key]:
            raise ValueError(f"changed {key}")
    for i, (a, b) in enumerate(zip(original["steps"], replay["steps"], strict=True), 1):
        for key in (
            "parent",
            "edits",
            "geometry",
            "rejection",
            "frontier",
            "incumbent",
        ):
            if a.get(key) != b.get(key):
                raise ValueError(f"step {i} changed {key}")


def plot(trace, out):
    import matplotlib.pyplot as plt

    rows = [{"step": 0, "metrics": trace["baseline"], "kind": "root"}, *trace["steps"]]
    fig, axes = plt.subplots(
        5, 1, figsize=(max(8, len(rows) * 0.95), 8), sharex=True, layout="constrained"
    )
    for row in rows:
        x, m = row["step"], row.get("metrics")
        status = 0 if not m else 1 if row.get("rejection") else 2
        color = ["#a7352d", "#9d6500", "#08796f"][status]
        axes[0].scatter(x, status, color=color)
        if not m:
            continue
        dc = [p["loss_W"] for p in m["paths"] if p["screen"] == "dc_screen"]
        axes[1].scatter(x, 1000 * m["loop_W"], color=color, marker="s")
        if dc:
            axes[2].scatter(x, 1000 * sum(dc), color=color)
        axes[3].scatter(x, m["peak_K"], color=color)
        failures = sum(p["overload"] for p in m["paths"]) + len(m["hot"])
        axes[4].bar(x, failures, color=color, width=0.45)
        if x:
            axes[0].annotate(
                f"from {row['parent']}",
                (x, status),
                xytext=(0, 7),
                textcoords="offset points",
                ha="center",
                fontsize=8,
            )
    axes[0].set_yticks([0, 1, 2], ["Excluded", "Exploratory", "Root / accepted"])
    axes[0].set_ylim(-0.4, 2.6)
    for ax, label in zip(
        axes[1:], ["Loop estimate (mW)", "Solved DC (mW)", "Peak rise (K)"]
    ):
        ax.set_ylabel(label)
        ax.ticklabel_format(useOffset=False)
    axes[4].set_ylabel("Overloads + hot parts")
    axes[4].set_ylim(bottom=0, top=max(1, axes[4].get_ylim()[1]))
    for ax in axes:
        ax.grid(alpha=0.18)
    axes[-1].set_xticks(range(len(rows)), [f"{r['step']}\n{r['kind']}" for r in rows])
    fig.suptitle(
        "Isolated stage  /  "
        + trace["config"]["policy"]
        + "     •     Gaps indicate unavailable measurements"
    )
    fig.savefig(out, dpi=150)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--verify-against", type=Path)
    args = parser.parse_args()
    if args.verify_against:
        verify_replay(
            json.loads(args.verify_against.read_text()),
            json.loads(args.trace.read_text()),
        )
    plot(json.loads(args.trace.read_text()), args.out)
