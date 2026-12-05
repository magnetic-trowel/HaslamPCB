# Oasis PCB Design

Board `pcbcorpus-justbuchanan-oasis-ledboard` from https://github.com/justbuchanan/oasis at `3462f162f80e`, file `pcb/ledboard/ledboard.kicad_pcb`. Licence Apache-2.0 (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/justbuchanan/oasis/3462f162f80e11c78705218441af37639d87bfdc/pcb/README.md, https://raw.githubusercontent.com/justbuchanan/oasis/3462f162f80e11c78705218441af37639d87bfdc/README.md.

## Description (upstream)

Project context (repository README):

Oasis is a fully open-source, mostly 3d-printed smart terrarium. It provides the ideal environment for humidity-loving plants like mosses, ferns, orchids, and many others. The design includes:

- high power LED lighting
- a mister for providing plants with water and maintaining high humidity
- fans for airflow
- a temperature/humidity sensor for monitoring environment conditions
- wifi connectivity to allow control and configuration from your phone or computer (see web interface)
- outer dimensions: ~8" diameter and ~13" tall

See the website for pictures, build details and more: 

This repository contains full sources for the CAD models (designed with CadQuery), electronics (designed in KiCad), and software (written in rust using the esp-rs libraries).

Most of this project is accessible to the average DIYer with access to a 3d printer, however the electronics portion of the project is a bit more involved. Fully-assembled electronics can be ordered from companies like JLCPCB by uploading the files from this repo, but this can be expensive for small order quantities. Those with the right equipment and experience soldering small parts could order the bare PCBs and components separately, then do their own assembly and soldering.

I'd like to eventually offer the assembled electronics as a kit, but don't have immediate plans for doing so. To express interest in a kit and to subscribe for future updates, please fill out this form:

## Measured from the board (withhold for a description-only test)

- 2 copper layers; outline 140.0 × 140.0 mm; 11 footprints, 11 nets.
- Corpus tags: 2layer, diff-pairs.
- Parts: connectors: Conn_01x02 [wire2board_smt_justin]; also 5 leds.
- Text on the board: Terrarium LED Board v0.3 github.com/justbuchanan/oasis.
