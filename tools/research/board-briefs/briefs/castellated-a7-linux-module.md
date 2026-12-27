# Solder-down Cortex-A7 Linux module for two-layer carriers

**Request:** one module PCB. It is soldered like a component onto customer carrier boards.

**Purpose:** our customers build small HMI panels and gateways in runs of 100 to 2000. They can lay out a two-layer board. They cannot lay out DDR or escape a BGA. The module does that for them.

**Success:** a customer with a two-layer, 1.6 mm carrier gets a working display, USB and Ethernet on the first spin, and passes radiated emissions without a shield can over the module.

## Fixed

- SoC: NXP i.MX 6ULL, 14 x 14 mm package, 0.8 mm ball pitch. Our kernel and bootloader already run on it.
- 512 MB DDR3L, one 16-bit device, at 400 MHz clock.
- eMMC, 8-bit bus, 8 GB or larger, boot device.
- 10/100 Ethernet PHY on the module. Magnetics and jack are on the carrier.
- Outline: 40 x 40 mm maximum. Smaller is welcome.
- Connections: plated half-holes on all four edges, 1.0 mm pitch or coarser, plus pads underneath if they are needed for heat or ground. Customers reflow the module; it also has to be possible to inspect and touch up every signal joint with an iron.
- Underside: completely flat. No components, because the carrier has no cut-out.
- Tallest part on top: 3 mm.

## Signals to bring out

| Function | Notes |
|---|---|
| Parallel RGB display | 18-bit, syncs, enable and pixel clock; 800 x 480, about 33 MHz |
| USB 2.0 high speed | 2 ports, one able to act as device; 480 Mbit/s |
| Ethernet | 2 pairs to the carrier's magnetics, 2 LED lines |
| SD card | 4-bit, for carrier use |
| Serial | console UART plus two with flow control |
| Other buses | 2 x I2C, 1 x SPI, 1 x CAN (transceiver on carrier), 1 x I2S |
| Control | reset in/out, power button, boot mode select, JTAG |
| GPIO | at least 8 not shared with the above |

All logic is 3.3 V. The pinout is part of the product: a carrier designer must be able to route it on two layers without the groups crossing each other. If the signal count, the ground returns and the pitch do not all fit within 40 mm, tell us which functions you would share and why. Do not save pins by dropping grounds.

## Power

- Single input, 5 V +/-10 %, from the carrier. Often a USB supply on a thin cable.
- Module alone: about 1.5 W running, 3 W peak.
- 3.3 V output to the carrier, 500 mA, for its small parts. Total input therefore peaks at about 1 A.
- Carrier 3.3 V loads must not be powered before the module is ready to accept signals from them. A console adapter left connected with the module off is a known problem: its idle-high line feeds the unpowered SoC through the I/O pin, and the next power-up fails.
- The 5 V may collapse at any moment. A brown-out must end in a clean reset, not a corrupted eMMC or a half-started rail sequence.

## Conditions

- Ambient -20 to 70 °C inside a closed plastic enclosure, no fan, no heatsink.
- 1.5 W continuous. Practically all of it has to leave through the solder joints into the carrier's copper. State the carrier copper you assume.

## Known difficulties

1. **Single-sided assembly.** The usual place for decoupling is on the back under the SoC and memory balls. That place does not exist here. SoC, DRAM, eMMC, PHY, converters and their inductors also share one face of a 40 mm square, so the noisy supplies end up millimetres from the DRAM and the crystals.
2. **The edge is the connector.** A half-hole signal with no ground neighbour has a long return loop through a two-layer carrier. The pixel clock, both USB pairs and the Ethernet pairs all cross here, and pixel-clock harmonics are what fails emissions on this kind of product.
3. **Flatness.** The module goes through reflow a second time on the carrier. A bowed module lifts its corner joints.
4. **Blank eMMC.** A new module must be programmable over USB from a bare carrier, and a customer must be able to recover one with a broken bootloader.

## Open

Supply architecture and sequencing, PHY, memory vendor, pin order, number of positions, and any underside pad arrangement. Up to six layers. Avoid blind vias and via-in-pad unless the design cannot be done without them; the module has to stay cheaper than the engineering it replaces.

## Not wanted

Wi-Fi, audio codec, battery charging, camera, gigabit Ethernet, carrier design. Test points for each rail are wanted, on the top side.
