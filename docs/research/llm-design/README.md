# LLM-driven circuit design

Scope: our attempts to go from a plain-language brief to a correct (not only well-formed) schematic. Not here: others' work -> [synthesis/schematic-generation-landscape](../../topics/synthesis/schematic-generation-landscape.md), [synthesis/part-selection-and-verification](../../topics/synthesis/part-selection-and-verification.md).
Keys: haslamsynth, typed circuit IR, LLM circuit design, schematic generation, independent LLM review

| Path | Status | One-line result | Page | Code |
|---|---|---|---|---|
| Typed circuit IR -> checked KiCad schematic, `.kicad_dru` and placement intent (haslamsynth) | worked (as a tool) | 7 designs build with 0 unwaived errors, 0 ERC errors, exact netlist round trip; but a clean build does not show a right circuit: the first checks reported 16 of 48 wrong circuits written without sight of them | [haslamsynth.md](haslamsynth.md) | `tools/research/llm-design/synth/` |
| Four LLM-made designs with independent LLM review | partial | every review "not ready": 0–2 blockers, 4–7 majors per design, mostly invisible to the checks | [haslamsynth.md](haslamsynth.md#results) | `tools/research/llm-design/designs/` |
| solar-small: brief -> schematic -> board -> haslam place/route -> physics scoring, end to end | partial | routed clean at 27 % density with the default recipe; board intent file built; gaps listed | [brief-to-board](../../topics/workflow/brief-to-board.md) | `tools/research/llm-design/designs/solar-small/` |
| Survey: schematic generation and part selection (others' work) | survey | code/typed IR beats raw `.kicad_sch` generation; ERC is a low bar | [schematic-generation-landscape](../../topics/synthesis/schematic-generation-landscape.md), [part-selection-and-verification](../../topics/synthesis/part-selection-and-verification.md) | — |

Related: [placement](../placement/README.md) (the intent file's relations and facts feed haslam's placer: `haslam/src/haslam/place/relations.py`, [intent-file-fields](../../topics/workflow/intent-file-fields.md)), [research index](../README.md).
