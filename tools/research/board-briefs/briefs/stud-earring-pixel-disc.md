# Pixel display on a 9 mm disc for a stud earring

Interfaces and limits first.

- **Supply:** two LR521 button cells in series, already inside the machined stud. The metal housing is positive; a fine wire up the hollow post is negative. Both get soldered to the back of the board by hand.
- **Outline:** round, 9 mm maximum, clean edge: metal prongs fold over the outer 0.3 mm.
- **Depth:** board plus everything on the back within 2.2 mm.
- **Front:** red LEDs only, on a regular grid that fills the disc. At least 32 pixels, no coarser than 1.3 mm pitch. More is welcome.
- **Programming:** bare contacts on the back, used before the board goes into the stud. Any small microcontroller.
- **Cost:** one ordinary board with plain through vias. No blind or buried vias, no second board stacked behind. Up to four layers. The factory assembles both sides, so tell me how the discs are held in the panel.

It plays small looping animations for an evening's photographs: two hours per pair of cells, about 2 mA average. No button.

Every via comes out between LEDs on the front and among parts on the back, so vias will probably limit the pixel count. These cells are feeble: on an earlier earring the display dragged the supply down until the processor reset. Ours should start by itself and keep running down to 2.2 V.
