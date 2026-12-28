# Supplied rule files and stale proposals

**The installed 0.5.8 kit passed all 11 controls.** A missing closing
parenthesis previously let an edit pass a project rule that should
have excluded the input. The new kit identified the rejected rule
file before proposing an edit.

The [offline check](rules_guard8.py) runs a fresh installed Python with
`-I` and no executable search path for the reviewer. It uses copies of
the bundled example and a separate native control on the saved
`analog1-211` input and its project. The optional native driver alone
receives an explicit trusted KiCad 10 path.

| Control | 0.5.7 | 0.5.8 |
|---|---|---|
| Valid project and custom rule | 9 choices, staged | 9 choices, staged |
| Neither optional file supplied | 9 choices, staged | 9 choices, staged |
| Truncated project | 9 choices, staged | Blocked, `.kicad_pro` |
| Missing closing parenthesis | 9 choices, staged | Blocked, `.kicad_dru` |
| Native input with valid width cap | 41 violations, no choice | 41 violations, no choice |
| Same native input with final parenthesis missing | 0 errors, selected trial 01 | Blocked before proposal |

The five remaining 0.5.8 controls reused the exact board path and
previously issued trial ID. Changing either valid file, corrupting either
file or removing the custom rule file stopped staging and left no partial
edit. The malformed proposal checks returned status 1 with zero trial IDs.
Reading the saved report with `--next` preserved the same reason.

The native pair used a deliberately restrictive test cap. The second
file omitted only the last closing parenthesis.

```text
(version 1)
(rule "Width cap" (constraint track_width (max 0.01mm)))
```

A successful static read still requires native refill, design-rule
checks and review of ignored checks and project exclusions.

## Reproduction

From the campaign directory under WSL, use an existing offline kit,
its absolute venv Python path and a fresh output directory. The full
native comparison also needs the private R8 archive and local KiCad
environment. The script saves `summary.json` and per-case evidence.

```sh
export D="$HOME/.cache/h19"
source "$D/env"
kit=R8rules8
review="$D/review2/${kit}client/bin/python"
bundle="$D/review2/${kit}-offline"
nice -n 17 python -B rules_guard8.py "$review" "$bundle/example" "$D/r8sense/check-$kit" \
  --archive "$D/editorR8" --host "$bundle/tools/review/review_trials.py" \
  --cli "$HASLAM_KICAD_CLI"
```

Use `kit=R8rings` for the earlier failure. Omitting all three optional
flags runs the nine example checks without KiCad.
