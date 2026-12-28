# UHF antenna distributor for eight wireless microphone receivers

Every show, somebody's voice drops out. Our school theatre has eight wireless microphones, and each receiver has two whip antennas, so there are sixteen whips jammed together in a closed steel rack. I want to put two proper antennas out by the stage and feed all eight receivers from them. My students plug this gear together, so it has to forgive mistakes.

The board has two identical channels, A and B. Each takes one antenna on a 50 ohm BNC and gives eight 50 ohm BNC outputs, making eighteen BNCs in all, everything on the rear edge of a 1U rack box. The board can be up to 420 mm wide and 200 mm deep. Our receivers have their A and B inputs at opposite ends of the back panel, so think about which connector order makes sixteen short patch leads bearable, and tell me what you chose.

Microphones are on television-band frequencies from 470 to 608 MHz, and I want that whole range usable without tuning anything. From antenna input to any output I'd like between 0 and +3 dB, reasonably flat over the range. That means the amplifiers only make up for the splitting and filtering.

What matters most is that the box doesn't invent signals. A singer with a 50 mW transmitter three metres from one of the antennas puts about -15 dBm into the input, and there may be several of them. Two carriers at 520.0 and 520.4 MHz mix in an overloaded amplifier and produce a false one at 519.6, which could be exactly where the seventh microphone lives. With two carriers of -15 dBm each at the antenna connector, I want those products at or below -90 dBm, referred back to that connector. I'd give up noise figure to get there; 7 dB for the whole path is acceptable. A transmitter held right against the antenna, say +10 dBm, may upset reception but must not damage anything.

There is also plenty outside the band. Reject signals below 300 MHz and above 800 MHz by at least 30 dB before they reach anything that can be overloaded. Phone base stations start just above 617 MHz. I know that is too close to filter hard with ordinary parts, so do what you reasonably can without hurting the top of our band.

Diversity only works if A and B are really separate signals. Whatever comes in on A should appear at least 40 dB lower on every B output, including when a connector is left open. Between outputs of the same channel I'd like 25 dB, because receivers leak their own oscillators backwards out of the antenna socket. A student pulling one lead mid-show shouldn't change the level on the other seven by more than 1 dB.

Two pieces of direct current need care:

- Some of our remote antennas have an amplifier in the head. The two antenna inputs should be able to send 12 V, up to 150 mA each, up the coax. Each needs its own switch, because our passive antennas are a dead short at DC. If someone leaves the switch on with one of those connected, that feed must limit safely for as long as it takes to notice, and the other channel must carry on.
- Some receivers do the same thing and put about 12 V on their own antenna sockets. So all sixteen outputs will meet DC coming the wrong way, sometimes from several receivers at once, and must block it.

The antenna cables run up to 30 m through the roof, get plugged in live, and collect static. Protect those inputs without a protection part that itself creates mixing products or eats signal at 600 MHz.

Power is a 15 V, 2 A plug-in supply on a locking barrel connector, reversed polarity tolerated. I expect the whole box to use well under 10 W including both antenna feeds. If you use switching regulators, remember their harmonics have to stay out of a receiver listening for microvolts at the far end. The rack is closed, reaches 45 °C and has no fan in this unit, and linear amplifiers run hot all the time, so the heat needs somewhere to go: the bottom of the steel box is available.

I want front-panel lights on a small cable: one for power, and one per antenna feed showing off, on or shorted. No microcontroller, no display, no remote control.

How the split is done, where the gain sits relative to it, and whether you use one strong amplifier per channel or several smaller ones is yours to work out. Pick amplifiers I can actually buy, and show me the gain and overload sums along the path, because that is the part I can't check myself. Four layers is fine. I have a borrowed network analyser and a spectrum analyser for one weekend, so some way to test a channel in stages would be welcome.
