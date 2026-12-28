# 120-channel droplet controller with position feedback

**Purpose.** Bench controller for university labs that move microlitre droplets across a disposable 120-electrode cartridge by energising the next electrode along. Droplets sometimes stick, so it must confirm each move and let the PC script retry.

**Drive.** Any electrode at 60 to 120 V RMS AC, 1 to 10 kHz, zero DC offset, sine or square. All the others must sit at the cartridge's common top-plate potential, not float. Force goes with voltage squared, so hold amplitude within 3 %, whether one electrode is on or sixteen, which is the maximum at once.

**Sensing.** A dry electrode is under 1 pF, a fully covered one about 25 pF. Wanted: 0.5 pF resolution for each energised electrode, all sixteen refreshed within 200 ms. Stray capacitance across switches, board and contacts will be far larger than the signal and differs by channel. A fixed offset we can calibrate out; one that changes with the pattern on neighbouring traces we cannot.

**Interfaces**

| What | Detail |
|---|---|
| Cartridge | 75 x 50 mm; 120 pads in two 3 x 20 blocks along the long edges, plus top plate and a presence loop; replaceable spring contacts, 2.54 mm grid |
| PC | USB-C, full speed |
| Power | 12 V, 2 A desktop adapter |
| Heater module | 12 V switched, 1 A, and one 10 k thermistor |
| Lid | two switch contacts, closed with lid shut |

**Safety.** Wet gloves go where the electrodes are. The load current is too high for the supply to be made touch-safe by limiting alone, so opening the lid or removing the cartridge has to kill the high voltage in hardware and bring every electrode below 10 V within 100 ms. Limit the supply to what the load needs. A spill bridging two pads should be a reported fault, not damage.

**Mechanical.** The cartridge sits on top of the board under the lid, so apart from the contacts that area needs a flat, bare top face, not warmed from beneath. Cables leave at the back. About 160 x 120 mm suits our case. Indoor use, 15 to 35 °C.

Switch devices, sensing method and MCU are open, but stock for 50 units must be realistic.
