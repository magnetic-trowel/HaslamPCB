# 60 Hz, 115 V sine supply for American clocks, turntables and an organ motor

An American electric clock keeps time by counting mains cycles, and the wall here gives 230 V at 50 Hz. A step-down transformer fixes the voltage but not the speed: a synchronous clock made for 60 Hz loses ten minutes in every hour, a record player plays flat, and a tonewheel organ sits about three semitones low. I want a quiet box that makes proper American mains for these machines and that can stay switched on for years in a living room.

**What it feeds.** One outlet, 115 V RMS, for one of these at a time or a few clocks together:

- synchronous clocks, 2 to 5 W each
- a turntable motor, 10 to 20 W
- the run motor of a tonewheel organ, up to about 50 W (only the motor; the organ's amplifier and its separate starting motor stay on their own supply)

So 60 W continuous, and up to 100 VA because these motors have a poor power factor. Some will ask for around twice their running current for a second or two when they start.

**Source.** A bought 24 V DC, 5 A desktop supply, which really delivers 23 to 25 V. I do not want anything on this board connected to the wall. A sine output takes its power in pulses, 120 per second, with peaks about twice the average. It must not hum from that pulsing, or trip when a motor starts.

**Transformer.** The step-up from the low-voltage side to 115 V is a separate 120 VA toroid bolted to the box, about 12 V to 115 V and rated for 50 Hz, wired to the board on both sides. I picked a toroid because it is silent, but it has almost no tolerance for direct current: a few tens of millivolts of offset from the bridge pushes the core towards saturation, and then it growls and heats up. The same thing happens if the output is switched on abruptly.

**Output quality.** 115 V within 3 % from no load to 60 W. Distortion under 3 % into a resistor, so the motors do not buzz. Frequency from a crystal reference good to 1 ppm at 15 to 30 °C, which is about 0.6 s of clock error in a week. There should also be an input for the one-pulse-per-second signal of a GPS receiver (3.3 V logic, 1 m lead, receiver powered elsewhere). When that signal is present, long-term error should be zero; when it comes or goes, the output must slide gently and never jump in phase, because a jump can knock a small motor out of step. An internal switch selects 50 Hz for testing.

**Starting and stopping.** The voltage should rise smoothly over two to four seconds. For the organ I also need a mode that starts at 50 Hz and glides to 60 Hz over several seconds, so that the motor stays locked. After a power cut it restarts by itself.

**When things go wrong.** Old wiring shorts, and old motors seize. An overload should first reduce the voltage; if it lasts, the unit shuts down and shows a fault until the button is pressed. A plug pulled from a running motor must not throw a spike at whatever else is connected, and loss of the voltage measurement must not send the output to 160 V. Shut down above 130 V whatever the software is doing. Fuse the 115 V side as well.

**Safety.** The output is as dangerous as any wall socket. It should float, with no connection to the 24 V side, the GPS input or the box. I handle the GPS lead and the front button with bare hands, so please treat everything between the 115 V side and the rest as mains-grade reinforced insulation, including whatever carries the voltage measurement back.

**Noise, heat and size.** There is an AM radio on the same shelf, usually tuned between 530 and 1700 kHz, and the lead to the clock is an antenna. Nothing in the unit may be audible from one metre in a quiet room, so no fan. Efficiency of 85 % or better at full load, transformer included. More important to me is idling: with one 3 W clock attached, the whole thing should waste under 5 W, since it will do that all year. The box is ventilated steel, with the toroid taking up half of it, which leaves 140 x 110 mm for the board and 40 mm of height. Put the 115 V terminals on the opposite edge from the 24 V input and the GPS connector.

On the front I want one button and two LEDs: running, and fault.

How the sine is generated and regulated, whether there is a microcontroller, the switching frequency, the filter and the method of nulling the offset are for you to decide. Use parts I can still replace in ten years, in packages I can get off with hot air.
