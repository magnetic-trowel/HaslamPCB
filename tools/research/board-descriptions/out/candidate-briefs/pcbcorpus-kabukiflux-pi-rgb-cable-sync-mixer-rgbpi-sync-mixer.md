# RGBpi cable sync mixer

Board `pcbcorpus-kabukiflux-pi-rgb-cable-sync-mixer-rgbpi-sync-mixer` from https://github.com/KabukiFlux/pi-rgb-cable-sync-mixer at `0b4273dd13ee`, file `kicad/rgbpi_sync_mixer.kicad_pcb`. Licence MIT (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/KabukiFlux/pi-rgb-cable-sync-mixer/0b4273dd13ee4344e625a34e6b0de684731fa4cf/README.md.

## Description (upstream)

Small PCB mod to mix the sync in the RGBpi cable to solve sync issues

Why?:
In order to eliminate/mitigate the sync issues on the cable we can do several options,
one is to use the common XOR mixer as usual, this other approach reduces the BOM
and enables the PCB to fit in the scart cable connector without any problem.

As you can see on this screenshot the original cable without modding induces a lot of 
DC bias on the sync causing some issues on some TVs, arcade monitors and so: 

With this mod we remove the DC offset not mixing into a full CSync signal but at least
we enable it to be used on more systems, of course the best approach is always the active sync
mixer with some gates but with this mod we restore at least the basic functionality.

Yes, the vertical period is not as good as with an active mixer but at least it removes the sync
issues on most devices with a very small BOM.

OSSC comparison:
Without modding:

Modded cable:

Description:
This is intended to be a very small PCB to be included inside the scart connector on the rgbpi cable.

It is valid for all the rgbpi cable versions, we will see on the installation procedure V1 and V2 cables.

In the BOM directory there's an interactive BOM with all the required components.

In the gerbers directory we have the gerbers to manufacture the boards.

In the KiCAD folder we can find the KiCAD project itself.

Schematics:
You can find here as well as the KiCAD files inside the KiCAD folder.

And yes, read below, no responsibility taken on bad use.

Special thanks to Retroark here on X

See LICENSE fo more information.

## Measured from the board (withhold for a description-only test)

- 2 copper layers; outline 7.4 × 6.0 mm; 9 footprints, 7 nets.
- Corpus tags: 2layer.
- Parts: also 4 resistors, 1 transistors.
- Title block: title: RGBpi ultracheap sync mixer mod; rev: 1.00; company: KabukiFlux / Retroark.
- Text on the board: RETROARK KBK RGBPI-CS.
