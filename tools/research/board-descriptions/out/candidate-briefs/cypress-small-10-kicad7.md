# Cypress: VLSI-Inspired Scalable GPU-Accelerated PCB Placement

Board `cypress-small-10-kicad7` from https://github.com/NVlabs/Cypress at `743b07c4e33d`, file `artifacts/benchmarks/small-10/kicad/small-10_kicad7.kicad_pcb`. Licence Apache-2.0 (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/NVlabs/Cypress/743b07c4e33dc52a00584d55d2e67f38f70957f5/README.md.

## Description (upstream)

Cypress is a scalable, GPU-accelerated PCB placement method inspired by VLSI. It incorporates
tailored cost functions, constraint handling, and optimized techniques adapted for PCB layouts.

How to Build:
You can build in two ways:

- Build without Docker by following the instructions of the DREAMPlace build at README_DREAMPlace.md.
- Use the provided Dockerfile to build an image with the required library dependencies.

Acknowledgement:
Cypress builds upon and extends the following open-source projects:

- DREAMPlace: A deep learning toolkit-enabled VLSI placement framework that provides the foundation for our GPU-accelerated placement engine.

- AutoDMP: An automated design methodology platform that inspired aspects of our hyperparameter tuning approach.

We thank the authors and contributors of these projects for their valuable work that made Cypress possible.

Citation:
If you find this work useful, please cite the following paper:

## Measured from the board (withhold for a description-only test)

- 2 copper layers; outline None × None mm; 136 footprints, 403 nets.
- Corpus tags: 2layer, placement-only, unrouted.
