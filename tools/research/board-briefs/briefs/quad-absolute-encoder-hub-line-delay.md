# Encoder hub for a gantry rebuild: four BiSS/SSI channels, any cable length

The card that read the four absolute encoders on my big gantry router is dead, undocumented and long out of production. The encoders and cables are fine, so I want a board that replaces it and talks to the PC running the new motion control.

Each of the four channels has to handle BiSS-C or SSI, chosen in software, up to 32 position bits. My cables run from 1 m, on the spindle head, to 100 m through the drag chains to the far leg. Each cable has a differential clock pair going out, a differential data pair coming back, supply and 0 V on 0.5 mm² cores, and two thin sense wires. They end in male 9-pin D-subs, which stay: 1/6 clock +/-, 2/7 data +/-, 3 supply, 8 0 V, 4/9 sense +/-, 5 screen.

**Timing is the hard part.** Every 100 µs all four positions must be captured, checked and sent. Short BiSS cables should run at 10 MHz; the 100 m ones at 1 MHz. Cable costs about 5 ns per metre each way, so 100 m returns the data a full microsecond late, and even 10 m at 10 MHz is a whole bit late. The hub must measure the delay on each channel and sample to suit, on every frame, because the chains warm up. SSI has no built-in way to do this, so a calibration run there is fine.

Two of the encoders sit on opposite legs of the same beam, and I compare them to keep it square. The capture instants *at the encoders* should agree within 50 ns, despite a cable difference worth 500 ns.

**Encoder power.** Each channel supplies 5 V or 11 V, selected per channel, up to 250 mA. The 5 V encoders want 4.75 to 5.25 V at their own connector, and at full load the 100 m run loses nearly 2 V round trip. The sense wires are there for that. But a broken sense wire must not cook an encoder, nor may one get 11 V because of a software slip or while the board is booting. A shorted cable should shut down its own channel only, and be reported. Encoders do get unplugged live.

**Everything else that connects**
- 24 V cabinet supply, 19 to 30 V, shared with contactors and brakes.
- 100 Mbit Ethernet to the PC, a small UDP packet every 100 µs. Position age should be constant and known, so time-stamp it.
- One RS-422 sync input, 10 kHz, from the motion controller. The capture follows it with under 20 ns of jitter, and free-runs if it stops.
- A firmware port, and a status light per channel.

The cables run beside spindle and servo motor cables. The far leg's metalwork can sit a few volts from the cabinet. The input protection has to cope without rounding off a 10 MHz clock.

I expect a small FPGA, but the device, the isolation scheme and the supply arrangement are yours. Pick one with free tools that is really in stock, in a package an ordinary four-layer board can handle.

It sits on a DIN-rail tray, 160 x 100 mm at most, encoders along one long edge and everything else on the opposite one. The cabinet reaches 55 °C with no fan. No motor outputs, limit switches or EnDat.
