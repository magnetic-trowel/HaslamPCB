# Four-channel interface for inductive gauge heads

Small machine shops have good used inductive gauging probes and dead display units. We want one board that drives up to four heads and reports position over USB to a PC and to a small remote display.

Channels must accept both common probe forms, in any mix: full LVDT heads, three windings with the secondary centre tap brought out, calibrated at about 3 V and 5 kHz into a 10 kohm load; and half-bridge heads with a single centre-tapped winding, calibrated near 3 V and 10 kHz into 2 kohm. Probes are specified to run anywhere from 1 to 10 V RMS and 2 to 20 kHz, so excitation must be settable per channel and stored with the probe's calibration. A 2 mm LVDT head typically gives 200 mV/V/mm, so 0.6 V per mm of core travel at 3 V drive; a half-bridge gives about a third of that.

Target resolution is 0.1 um over a +/-1 mm stroke. That is 60 uV at an LVDT head and about 22 uV at a half-bridge. The shop measures taper and roundness by differences between heads on a turning part, so all four must be read at the same instant. We need 100 readings per second per channel at that resolution, and 1 kHz with less.

The reading must not move when the drive amplitude drifts, and a broken winding or lead must show as a fault, not as a plausible size.

Watch two things. Probe cables are 2 to 5 m of screened multicore and the phase shift this adds differs from probe to probe. And four heads excited at once, with their cables bundled in one conduit, will beat against each other through the cables and the shared excitation supply. Moving one head through its full stroke must not shift another by more than 0.1 um.

Power is USB or a 12 V adapter; running everything at 10 V drive may need the adapter. The display hangs on up to 3 m of cable and wants RS-485 and 5 V at 100 mA. Small desk enclosure, probe connectors along one edge. Our probes mostly end in five-pin DIN plugs; we will make adapter leads. Converter, demodulation scheme and MCU are open.
