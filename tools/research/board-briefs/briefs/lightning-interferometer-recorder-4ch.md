# Four-channel VHF recorder for lightning interferometry

We map lightning by timing its radio noise. Three flat-plate antennas stand at the corners of a triangle about 40 m on a side, and the tiny differences in arrival time between them give the direction of each spark channel, tens of thousands of times per flash. A fourth antenna records the electric-field change. Our present system is a desktop PC with a commercial digitiser card. It draws too much power for a remote site and it is deaf while it writes to disk. I need one board to replace the PC and card in a field hut through a storm season.

**What it records.** All four channels sampled at the same instants, 180 MS/s, 16 bits, continuously into a memory ring. When a trigger comes, the board keeps a full second, typically 0.4 s of it from before the trigger. That is 1.44 GB. Storms do not wait, so while one record goes out over gigabit Ethernet to a small logging computer (13 s or so at best), the board must still be able to capture the next complete flash. Triggers come from a level on any VHF channel, decided in the FPGA, or from a 5 V logic input on a BNC.

**VHF inputs.** Three 50 ohm inputs on coax from the antennas. Each antenna has its own separately powered preamplifier with about 30 dB of gain, so your inputs do not feed power up the cable. Useful band is 20 to 80 MHz. Full scale should be close to 1 V peak to peak, with input noise no worse than 10 nV/√Hz, so that the sky and not the board sets our floor. Clock jitter at the converters should be about 0.3 ps rms or less, which keeps it below the converter's own noise at 80 MHz.

There is an awkward neighbour: FM broadcasting. At this sample rate, 90 to 108 MHz folds back onto 90 to 72 MHz. The nearest strong station is on 101 MHz. I want it at least 40 dB down, and I will give up everything above 72 MHz if that turns an absurd filter into a sensible one. Aircraft radio from 118 MHz up folds into the middle of our band, so it needs at least 60 dB.

**Timing between channels.** A fixed offset is harmless because we calibrate it with a common pulse. Drift is not. Over a day the hut goes from 5 to 40 °C, and I would like the relative delay of the three VHF channels, filters included, to stay within 50 ps.

**Field-change input.** From an integrator already in its own box: ±5 V, 100 Hz to 5 MHz, into 1 kohm or more. It is sampled with the others.

**Time.** A GNSS receiver on the board, with an SMA for an external active antenna, should let us tag any sample to UTC within 100 ns.

**Power.** A 12 V, 100 Ah lead-acid battery, 10.5 to 15 V, on 3 m of cable, sometimes with a solar charger attached. Total draw must stay under 25 W, which gives us a full day from half the battery. Tolerate reversed leads.

**Where I expect trouble.** The weak signals and the noise makers occupy the same band. The memory never stops, moving about 1.6 GB/s when a record is also leaving, and the converter outputs, the switching supplies and the Ethernet all have energy between 20 and 80 MHz. On a correlator, noise common to two channels is worse than noise in one: it looks like a real source sitting at a fixed point in the sky. With the inputs terminated and everything running, including a transfer, I want no board-made line in the band above -95 dBFS, and less than 1 % correlation between any two channels over a full record.

The other trouble is close strikes. The coax shields come to an earthed entry panel with gas tubes, but a tube lets through several hundred volts for a fraction of a microsecond before it fires. The inputs, the trigger and the GNSS antenna port have to survive that repeatedly, without the protection loading 80 MHz or distorting a signal near full scale.

**Mechanics.** It goes in a closed metal case with no fan, since dust and insects kill fans here. The case can take heat from the board if you give it somewhere to do so. Signal connectors on one edge; battery, Ethernet and a debug port on the opposite one. A few LEDs for lock, armed and recording. Size is not critical.

I will write the FPGA code and would like an AMD part because we have the memory controller working already. Converter, memory type (a laptop module is acceptable), filter design, clock source and supplies are yours. We are building three, so I would rather pay for a good converter than save on it, and buying it separately is fine. Preamplifiers, the entry panel and the logging computer are ours.
