# DC-01 native engineering demo

Board `pcbcorpus-jangtrinh-design-os-3d-blender-desktop-companion` from https://github.com/jangtrinh/design-os-3d-blender at `0fa32f46f261`, file `docs/reviews/dc-01/r02/cad/desktop-companion.kicad_pcb`. Licence MIT (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/jangtrinh/design-os-3d-blender/0fa32f46f261009f14cf318c8c4b3137f210a667/docs/reviews/dc-01/r02/README.md, https://raw.githubusercontent.com/jangtrinh/design-os-3d-blender/0fa32f46f261009f14cf318c8c4b3137f210a667/README.md.

## Description (upstream)

Open index.html in a browser. The page and media work offline. The MP4 has no audio.

Included deliverables:
File | Content
dc01-native-animatic.mp4 | 120 original 1920 × 1080 Blender poses, held at selected chapters for a 39-second review; encoded at30fps by repeating frames, not synthesized in-between motion
native/dc01-demo.blend | Editable saved animation with the assembly at frame1
native/dc01-assembly.blend | Full H13 assembly with all26 routed base connections
native/dc01-engineering.blend | Frozen I06 mechanical/electronic/control assembly before harness
DC01-P03-print-kit.zip, print/ | 18 STL parts, two core3MF plates, native print bake and source-bound checks
electronics/ | Editable KiCad schematic/PCB and local libraries, BOMs, pin/wire maps, actual Gerber/Excellon candidates and native ERC/DRC records
reports/ | Original revision-bound reports for geometry, wiring, print, animation and video

Print and electrical status:
Digital geometry/export checks: complete in the recorded scope. Physical manufacture and battery operation: BLOCKED. Physical sample count:0.

P03 contains geometry-only3MF files, not printer profiles, supports or G-code. Follow print/README.md: keep scale100%, assign actual PETG/TPU profiles, inspect support/brim space and evaluate first-layer contact. The18 meshes in print/print.blend retain original datums; the3MF build-item translations produce the plate layouts. Do not print the source-only scene or rotate parts twice.

The custom board is a carrier for a purchased ESP32-S3 module, not custom silicon. Native KiCad A04 reports0 ERC violations and0 DRC violations, unconnected items or schematic-parity issues. Actual passive/connector selection, battery lot/polarity, charge-temperature limits, operating undervoltage behavior, lead-fuse coordination, rails/transients, closed-case temperature, firmware and RF trials remain open.13 harness endpoints remain placement/termination proposals. See electronics/bench-validation.md and reports/harness/handoff.json.

The installed raised charger screw cannot be reached by the modeled driver and must be tightened during preassembly. The source service sequence records tested sampled poses and a detected former collision. Continuous transit, physical tools, tightening torque and wiring service movement are not established.

Source pins and reproducibility:
Full assembly: 526b2ca2822be17287f49f6fd3682295e700f269b11ade47891f94b5bbe67ab9

Native animation: 5562660ab43d6cae029b5a8b439c47e4f3704a538546636bd026c22f918524cd

MP4: d9b937f4eafc427c39a8a9aef4b26c948c2b8cfb82e17b1a77aad4745c8a2780

manifest.json and SHA256SUMS identify the delivered bytes. From this directory, run shasum -a256 -c SHA256SUMS. Original reports retain their original Mac workspace paths and hashes; package copies are separately listed in the delivery manifest. Reproduction scripts remain in the project's builds/desktop-companion workspace; the editable Blender/CAD files are included here. The120 raw native frames are preserved in presentation/D05/native-frames in that workspace and are not duplicated in this compact archive.

Project context (repository README):

design:os · 3D Blender · agent operating system

An AI agent that builds parts natively in Blender, and shows its evidence.

Agent skills, a verified bpy knowledge base, an AGENT_OK / AGENT_FAIL execution contract and a production gate for Blender 5.2 LTS. Every worked build below ships with what was checked and what was not.

Live site · Installation · MCP config · Worked builds · Host tests · design:os ecosystem

Native renders from the worked builds:
DC-01 desktop companion | CK-001 reference keyboard | Robot arm

Rendered in Blender, no added captions or banners. Names, development status and evidence limits live next to each build. Media provenance · the full set on the live site.

Geothermal ORC components:
ORC images are derivatives of native renders; their source models are not in this public checkout.

Component | Gallery | Evidence scope
C01 · Wellhead | Overall and valve details | Render review imagery; physical qualification is separate.
C02 · Separator | Vessel, nozzles and instrumentation | Render-only detail set, including the repaired vapor interface.
C03 · Exchanger train | Overview, bellows, instruments and hardware | Current R7 HQ imagery; source-derived details retain their stated technical limits.
C04 · Three-stage exchanger | Circuit layout and installed instruments | Verification previews; full detail and HQ delivery remain in progress.
C05 · Turbine–generator | Eight HQ overall and close-up views | Refreshed cabinet revision; final media integrity and 

## Measured from the board (withhold for a description-only test)

- 2 copper layers; outline 54.0 × 46.0 mm; 24 footprints, 20 nets.
- Corpus tags: 2layer, audio, battery, esp32, rf.
- Parts: ICs: Seeed_XIAO_ESP32S3_nonSense; connectors: BQ24074_OUT [J1], DISPLAY_5206 [J2], I2S_AUDIO_OPTION [J3], POWER_SWITCH [J4], S7V8F5_WIRED [J5], MOMENTARY_BUTTON [J6], CHARGER_PROGRAM_NTC [J7], 103AT2_PACK_SENSOR [J8]; also 4 resistors, 5 capacitors, 1 diodes.
