# Firm middle for a headphone amp on a 24 V brick

**Job.** From one 24 V, 1.5 A external supply, give a DIY stereo headphone amplifier +12 V, 0 V and -12 V. The two halves must stay equal while the 0 V wire carries music.

**Why a pair of resistors won't do.** All the headphone return current goes into the middle. Worst case is 8 V peak into 32 ohm on both channels, in phase: 500 mA, either direction. Any voltage it makes there is heard in the other ear.

**Wanted**
- Middle moves no more than 5 mV peak at that current, 20 Hz to 20 kHz, measured at the output terminal.
- Halves equal within 100 mV at rest. Amplifier idles at 40 mA.
- No hiss or whistle added. No switching converter on this board.
- Stable with whatever the amplifier hangs on it. Mine has 2,200 µF from each rail to the middle, at the end of 15 cm of wire. Other builders will have none.
- No thump at plug-in or when the plug is pulled.

**Heat.** The current goes through the splitter with about 12 V across it. Both channels at full sine is close to 4 W lost on this board. It must stand that for ten minutes in a closed aluminium case at 40 °C.

**The nasty fault.** Many laptop-type bricks tie their negative output to mains earth. So does a desktop PC, through the audio cable, to my 0 V. Together they short the middle to the negative rail. The splitter should survive that indefinitely, not cook quietly, and light an LED that says the supply is the wrong kind. It should recover by itself when the short goes. My amplifier can stand the full 24 V on one half meanwhile.

**Fit.** 80 x 50 mm at most, beside the amplifier. Barrel jack in at one short edge, three-way screw terminal out at the other. The case wall is available as a heatsink along one long edge. Through-hole or hand-solderable surface mount, two layers.

**Yours.** Integrated buffer, op amp with transistors, or all discrete. How the current is limited. Whether reversed input polarity is blocked or only survived; the lost volts come off my output swing, so keep them small.
