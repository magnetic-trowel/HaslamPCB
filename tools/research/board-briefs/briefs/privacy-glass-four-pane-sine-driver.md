# Four-channel sine driver for switchable privacy glass

Switchable privacy film is, electrically, a very large and slightly lossy capacitor. It is milky at rest and clears when AC is applied. I need a board that drives four panes independently from one isolated 24 V DC supply, for bathrooms and meeting rooms where people notice hum and video calls show flicker.

Assume 8 µF per square metre and panes of up to 3 m². At full drive, 65 V RMS and 60 Hz, each pane takes roughly 0.6 A RMS, almost all of it reactive: close to 150 VA circulating with all four on, while the film itself dissipates at most 4 W per square metre. That energy has to be reused. The 24 V supply is good for 4 A, and I don't want its current swinging more than about 10 % at twice the output frequency. Losses in the electronics should stay under 20 W with everything fully clear, because the box has no fan.

What each output must deliver:

- a sine from 0 to 65 V RMS, dimmable in steps too small to see, with fades of 0.2 to 5 seconds
- frequency settable from 50 to 60 Hz, all four channels locked together in frequency (their relative phase doesn't matter to me)
- distortion below 3 %, from a quarter of full voltage up, into anything from a 0.2 m² offcut to a full pane
- less than 100 mV of average DC, held over temperature and years, since DC slowly ruins the film

Sharp edges are the enemy twice over. They make the laminate sing, and the leads to the panes are up to 10 m of plain two-core cable, which is a fine antenna. Whatever switching you do has to be gone before the terminals. The load can be 24 µF, or nothing at all with a wire off.

Panes fail at the busbar or a cut edge, usually as a dead short and sometimes as an arc that comes and goes. A shorted output must shut off fast enough that nothing is damaged, within about 10 µs, and the other three must carry on with no visible dip. Retry a few times, slowly, then latch off and report it. Report an open pane too.

Control comes from four wall switches (dry contacts, up to 20 m of cable) and an RS-485 bus running Modbus. A small microcontroller on the board handles fades, faults and the bus; any common family will do, provided the sine generation cannot stop with an output frozen at DC if the firmware hangs. Give me a status LED per channel.

At 65 V RMS the outputs are above what I would let anyone touch, and the internal rail will be higher still. The wall-switch and RS-485 wiring gets handled by decorators and IT people, so one failed part must not put pane voltage on it. The output terminals need shrouded, finger-safe connectors, on the opposite side from the 24 V and control wiring. Any internal rail should be below 50 V within ten seconds of power being removed.

The board sits in a ventilated metal box above a ceiling, 0 to 45 °C ambient, no more than 200 x 140 mm and 35 mm tall. No audible whine from the magnetics at one metre. Amplifier topology, bus voltage, isolation boundary and the way energy is shared between channels are your decisions. Tell me briefly why.
