# ULK

Board `pcbcorpus-goga64-ulk-ulk-4ead33` from https://github.com/Goga64/ULK at `32fccf4621cc`, file `KiCad/ULK_pg1316s_Original_Silkscreen/ULK.kicad_pcb`. Licence MIT (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/Goga64/ULK/32fccf4621cc56d1907aa7889cb8d95d5e8625b5/README.md.

## Description (upstream)

Low profile split keyboard with Corne 42 Layout and Cherry ULP switches. Made to be used on top of a laptop keyboard to provide the ultimate split experience on the go.

Sound:
I have recorded some samples. For all of them the keyboard was on a mousepad.

I prefer the sound of the ULP Click, although it is still not as nice as the full size switches.

Feel:
The Cherry ULP feel quite satifying to type on, however they are a bit heavy coming in at 65g. The PG1316s though I'm not as impressed by, I got the 35g version which is very light, it makes the typing feel effortless, it doesn't really feel like anything. With it I also struggle with typos while writing as extra letters will just appear out of nowhere. It is definetry something I need to get used to before I can give a better oppinion. I will probably want to try the 60g version of them in the future and if they made a 50g version I would build another keeb with them immediately.

Main Components (for the non solar version):
Name | Specification | Notes
Switches | Cherry ULP or Kailh PG1316S | You can find more about the ULP at Cherry_MX_ULP
Keycaps | 1U Kailh PG1316S Keycaps | —
Diodes | 1N4148W in SOD-123 package | —
Microcontroller | SuperMini NRF52840 | Compatible with nice!nano V2 and alternatives (GitHub link)
Power switch | 7Pin Mini Slide Switch | —
Reset button | 3x6x4.3mm push button | Will change to an smd one after testing samples
Battery | ~100mAh 401525 LiPo or smaller | Prototype photos show 750mAh HiV battery due to shipping delays

Optional Components:
Name | Specification | Notes
Non-slip | 1 mm Silicone Rubber Strip, Self Adhesive | Increases overall thickness to 6.8mm
Kapton tape | Polyimide insulating tape | To cover through-hole components on bottom of PCB

Inspirations:
- foostan/crkbd
- mctechnology17/zmk-config
- pashutk/Cherry_MX_ULP
- zmk-config-mikefive
- ZMK

## Measured from the board (withhold for a description-only test)

- 2 copper layers; outline 275.51 × 105.6 mm; 124 footprints, 90 nets.
- Corpus tags: 2layer, keyboard.
- Parts: ICs: 2× ProMicro, 2× PinHeader_1x02_P2.54mm_Vertical; switches: 42× SW_PUSH [CPG1316S01D02_kailhspecsheet_mikefive], 2× PCM12SMTR [SW_PCM12SMTR]; also 42 diodes.
- Text on the board: ULK by GOGA_OO.
