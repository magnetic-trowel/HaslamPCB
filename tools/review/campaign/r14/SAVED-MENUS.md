<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# An offline handoff for saved portfolio comparisons

On the first five combined circuits many layouts survived when electrostatic
effects were considered. The Gain 38867 portable menu had five layouts and
over nine thousand bytes of JSON. It retained all five. Going back to the
full solver every time an author wants to inspect a different pair wastes
time, and asking the model to reconstruct column order invites mistakes.

This iteration uses the existing saved portfolio output. It does not
reroute, change a benchmark selection, or tell the model how to value a
femtofarad against a nanohenry. The first five blank groups and the first
development edits are development inputs. Test the same program on the
remaining cases, including every refusal. A validation on saved data
cannot establish an additional benefit on a new model run.

## Checks

* Use the actual offline executable from the archive on every completed
  0.12.4 blank and matched edit report. Use the same command line for each.
  The command must not need the original board paths, a CAD installation
  or an internet connection.
* In a held menu keep every label, pass back the holds, and give no
  ranking. On a clear menu retain every original reported option, bind
  all displayed measurements by the corresponding ordinary or charge
  column order, and preserve the input and candidate hashes on drill-down.
  Never treat a sign reversal as an unqualified gain.
* Recheck all reported minima and pair changes against the actual input
  fields. A five-significant-figure display can collapse an otherwise
  separated comparison. Abstain where stored precision no longer supports
  it. Record saved data bytes, handoff bytes, execution time and resident
  memory. Byte savings measure serialization only. No implied token count.
* Use the held-out numerical referee for direction checks on exactly the
  same layouts and quantities, including adverse changes when a candidate
  leads on a different axis. Count opposite, unresolved, unavailable and
  unopposed cases. Do not give credit on a hold or when no sign is reported.
* Keep the already registered experiments and package versions distinguishable.
  Core accuracy and comparative timing use the frozen releases.

## Why another release was needed

An independent exercise with a copy of the **0.12.5** archive found a
real explanation gap. Three Gain drawings included the original poses
rerouted by the shared host and two different assisted options. The
comparison retained an option that looked worse on every printed objective.
Loss and drop were actually better on its return. The original calculation
included these measurements in the decision and omitted them from the text.

**0.12.6** names the individual load and return explicitly. On the same
three inputs, the return on the host control dissipated 1.413–1.451 µW
against 1.953–2.007 µW on the assisted first attempt. Drop was
32.38–33.26 µV against 48.24–49.55 µV. The new report shows assumed
35 µm copper, a 20 °C copper model, 20 µm via plating and absent heating
results. These are portable model readings. The membership, retained
choices, charge and earlier visible intervals still match.

Two further observations led to release checks.

* Among 48 placement suggestions, the alternative had lower estimates
  without any higher estimate on eight. It had mixed movements on 29.
  On 11 it offered no improvement across the displayed estimates. The
  archived command now marks those 11 as exploratory, points to another
  trial with at least one lower estimate in nine cases, and does not
  alter an ID or staging order. Verified against the actual saved
  placement reports under `python -I -S`. No inference about routed gain.
* With a virtual memory limit of 600 MiB, the 0.12.5 Sockets assisted
  review and a two-layout field comparison both raised an unhandled
  sparse allocation exception. Release 0.12.6 returned a structured
  resource refusal and exit code 1 in both cases. Neither assigned a
  physical optimum. This tests a catchable allocation refusal. An
  external process kill can still leave no evidence.

## Reproduce

`WORK` is the private campaign directory, `GRADE` the unchanged
independent referee directory, `PYTHON` the isolated interpreter and
`CLI` the archive's extracted Python program. Supply completed paired
receipts for every input slot. Invoke both the archived-results and
remeasurement modes. The second pass includes newly disclosed per-net
values. Partial executions are resumable, each under a unique summary
name. Use the final check without `--partial` for coverage totals.

```sh
python saved_menus14.py "$WORK" "$PYTHON" "$CLI" read final
python saved_menus14.py "$WORK" "$PYTHON" "$CLI" fresh final --refresh
python saved_verdict14.py "$WORK" "$GRADE" read final read-evidence
python saved_verdict14.py "$WORK" "$GRADE" fresh final fresh-evidence
```

[The first reader](saved_menus14.py) checks all commands in an
isolated interpreter with empty tool search path and site packages
disabled. New field solves require the listed dependencies.
[The second reader](saved_verdict14.py) only compares independently
verified quantities. Its per-net loss requires PEEC and four
finite-volume variants on matched evidence. A reported minimum needs
separation from **every** competitor. Unmatched axes include individual
drop where the reference exposes only the overall worst drop. They
receive no credit. A label with no uniquely separated minimum can still
be a good compromise. Read eligibility and failure information before
using the retained set.

## Joint physical comparisons

[The paired objective check](joint14.py) enumerates every pair of the
nine original and three charge-risk measurements. Require one qualified
drawing to be lower on both objectives than all eligible drawings of the
competing method on the same start and supports. The calculation keeps
separate minima from different drawings distinct, even when produced by
the same author. None of these two-objective comparisons establishes
global dominance.

## What the author sees without any competing method

Use [owner14.py](owner14.py) to project the original native receipts
and constraints onto each author's own first and revised board. A
different label for identical saved copper does not create an option.
The author gets no original human copper, feedback from an alternative
method or access to the referee. A single saved board cannot imply
an improvement. After identity checks, run the actual release on the
two surviving copies with their own identifiers. Compare each displayed
choice against the independent reference. Count an unconfirmed, missed
and opposite decision separately. Credit a start with two useful layouts
only when a different measurement definitively favors each of them.
These are follow-up measurements of the portable tool, not new model
responses or changes to routed yield.

```sh
python owner14.py "$GRADE" "$WORK" "$WORK/author127" "$PYTHON" "$CLI" final
```

## Offline checks on the complete archive

The 51 input groups comprise 24 starts and 27 routed edit opportunities.
Three had no distinct pair. In both replays the remaining 48 contained
204 label requests. The isolated reader produced every overview and
detail response, including 21 held menus per replay. Neither an offered
tradeoff nor a held reply can be interpreted as physical approval.

| Input | Full report bytes | Short reply bytes | Minima | Confirmed | Opposite | Unmatched axis | Unresolved | Missing |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Saved 0.12.4 | 411,837 | 78,503 | 218 | 133 | 1 | 63 | 14 | 7 |
| Recomputed 0.12.7 | 466,598 | 95,631 | 293 | 168 | 1 | 100 | 15 | 9 |

The byte counts describe the 48 overviews and exclude optional
drill-down. The new reader exposed a shared-return disagreement on
the same [Scan edits](SHARED-RETURN.md) as the old one. Do not count
it twice as a different physical problem. Smaller replies give the
model less text to parse. They do not establish lower billed tokens
on the fresh placement task. The [offline examples](EXAMPLES.md) include
a measured tradeoff and a refused request.
