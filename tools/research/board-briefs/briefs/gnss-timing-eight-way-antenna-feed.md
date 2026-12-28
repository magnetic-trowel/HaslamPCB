# One roof antenna for eight GNSS timing receivers

**What we need.** Our timing lab has one good roof antenna and eight receivers under comparison, each expecting an antenna of its own. This 1U rack board feeds all eight. Receivers get swapped weekly, and that must not disturb the others.

**Signal.** One SMA from the antenna, eight SMAs to receivers, all 50 ohms on the rear edge. Bands are 1164-1214 MHz and 1559-1610 MHz. Net gain to each port should be 0 to 3 dB in both. The antenna has 38 dB of gain and the cable loses 12 dB, so 5 dB noise figure is fine. Phone masts nearby are the main interference.

**Delay is the product.** We calibrate out fixed delay; we can't calibrate out change. Combining the two bands to remove the ionosphere multiplies any L1 error by about 2.3, so I want each band's delay stable within 100 ps from 15 to 35 °C. Sharp filters are the obvious suspect.

The commercial splitter we tried has about 16 dB between ports. A 2 m patch lead left open at its far end reflects into the other outputs and looks just like multipath. I want 40 dB between any two outputs, whatever is or isn't connected.

**DC on the ports.** Receivers put 3.3 or 5 V on their connectors and raise an alarm if no antenna draws current. Each port should draw 10 to 30 mA, survive 15 V by mistake, and pass no current to another port or to the antenna. They run from different supplies, some switched off.

**Antenna power.** The board supplies 5 V at up to 150 mA. A short must be survived indefinitely. A short, or a draw below 5 mA, operates an isolated changeover contact in our 24 V alarm loop that also signals loss of power. Separate front-panel lights for short and open, please.

**Supply.** Two independent 12 V rack feeds, 10.5 to 14 V. Either one alone runs everything, and losing one mustn't cause a glitch the receivers can see.

**Surges.** The 40 m antenna cable has an arrestor where it enters the building. Handle what gets past it without adding delay that wanders.

Splitting and gain arrangement are yours. No processor needed. Four layers is fine.
