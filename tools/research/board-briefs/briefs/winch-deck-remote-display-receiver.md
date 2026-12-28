# Display-end receiver for a sonar screen on an open winch deck

On our 14 m survey launch the acquisition computer lives in a dry locker forward, but the person who needs the picture stands at the stern winch, watching the sonar trace while paying out cable. We want a 15.6 inch sunlight-readable touchscreen there, fed by one harness 10 m long. A tablet over Wi-Fi was tried and lagged by half a second, which is long enough to put a towfish into the seabed.

The computer end is settled. It takes HDMI and sends 1920 x 1080 at 60 Hz, 24-bit, over two FPD-Link III lanes from a DS90UB949. I need the board that sits behind the panel, and it should use the matching DS90UB948 deserializer, because the register set-up we have is for that pair. We have no HDCP content, so please don't substitute the HDCP version.

**What arrives.** The harness has two 100 ohm shielded pairs, each carrying about 2.6 Gbit/s downstream with the slow control channel coming back on the same wires. Beside them is a two-core supply cable, 1 mm² per core, about 0.36 ohm out and back. The far end is the vessel's 12 V system: 10.5 to 15 V normally, dips to 7 V for a second or so when an engine cranks, alternator transients clamped upstream to 40 V, and sooner or later somebody will wire it backwards.

**What it drives.**

| Load | Need |
|---|---|
| Panel video | dual-link LVDS, 24-bit, VESA bit order, short cable to a 30-pin panel connector in the common full-HD pin order |
| Panel logic | 3.3 V, 1 A typical, 1.5 A peak |
| Backlight | six LED strings, about 36 V at 100 mA each, matched to a few per cent |
| Touch controller | 3.3 V, I2C with interrupt and reset, 100 mA |

At full brightness I make that about 30 W from the cable, about 24 W of it backlight. At the low end of the normal supply range the current passes 3 A and more than a volt is lost in the harness.

**Behaviour I care about**

- Touch reports go back to the computer over the link's own control channel. There is no other data cable, and I don't want to add one.
- Brightness is commanded from the computer the same way. The range must be wide: full output at noon, and at night low enough that the operator can still see the deck, say 0.5 %, without visible flicker or banding on the screen.
- During a cranking dip the backlight may dim or go out. The video link must stay locked, because re-locking and restarting the panel takes seconds just when the winch is being started.
- If the link does drop, the screen should go dark promptly. A frozen or scrambled sonar trace is worse than none.
- The panel maker insists on an order for logic supply, LVDS data and backlight, both on the way up and on the way down, including when somebody pulls the plug.
- The picture must come up without anyone pressing anything, whichever end is powered first.

**The part I expect to be difficult.** Ten metres is close to the published reach for this chip at this rate, so the signal arrives heavily attenuated and there is little margin for the connector and board to spend. Centimetres away, a boost converter is moving 20 W, and dimming steps pull amps through the same harness. The supply return and the pair screens join the same two boxes, so some of that current will prefer the screens. We have also seen what a badly behaved screen does to a marine VHF set: the antenna is two metres away, listening at 156 to 162 MHz, and the LVDS bus and the converters both have plenty to say there.

**Housing.** The board is fixed to the back plate of a sealed aluminium case, which is also the only heat sink. In full sun the air inside reaches 70 °C; in winter it starts at -10 °C. Keep to 160 x 100 mm and no more than 12 mm above the board. The harness comes in through a gland on the bottom, so its video and power connectors belong together on one long edge, with the panel, backlight and touch connectors on the opposite one. Everything must latch, since the launch slams. Salt air gets in whenever the case is opened, and we will conformal coat all but the connectors.

I have not chosen a harness connector: it has to hold 100 ohms at these rates and lock. Converter types, protection scheme, LED driver, whether a small microcontroller is needed for sequencing and brightness, and the layer count are also yours. A test point or two that lets us judge link margin on the real cable would be well spent. The computer-end board, touch glass and case are not part of this job.
