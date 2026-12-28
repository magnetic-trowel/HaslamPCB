# Bench tester and gentle rejuvenator for picture tubes

Nobody rebuilds picture tubes commercially any more, so a tired tube from an arcade monitor, broadcast monitor or vector display either gets coaxed back or thrown away. The instrument everyone uses for this is a 1970s or 80s tester with drifting meters and a rejuvenate button you hold down while watching a needle, hoping to let go in time. I want a modern board that measures properly and, when I ask it to rejuvenate, delivers a known dose and stops itself.

It works only on the electron gun, through the pins in the tube neck. The final anode is never connected. The tube is out of circuit.

**What it connects to**

- Up to three cathodes, control grid (G1), screen grid (G2), focus grid and two heater pins, on one keyed connector rated for these voltages. Focus isn't tested, but don't leave it floating. From there a harness of about a metre goes to interchangeable tube sockets that I'll make.
- USB to a PC for logging. It must also work with no PC, from a small display and a few controls on the front panel.
- A 24 V, 3 A desktop power brick.

**Testing**

The heater supply is DC, set anywhere from 2 to 14 V. It must give 2 A up to 7 V, 1 A up to 10 V and 600 mA above that. Most tubes want 6.3 V, some small ones 4.5 V. A cold heater looks almost like a short, so bring it up gently, and tell me if it is open. The heater must float, because leakage from heater to cathode is one of the faults I'm hunting.

G1 bias goes from 0 to -180 V, since the old testers stop at -100 V and flatter broadcast tubes. G2 goes from 0 to 700 V, for older delta-gun types. Neither has to supply more than about 5 mA during a test. The board measures each cathode's emission from near cutoff, around 10 µA, up to 2 mA, to 2 % of reading. I want the three guns read in quick succession so I can compare them. The life test repeats the emission reading with the heater turned down 15 to 20 %.

Leakage is measured between G1 and each cathode, between G1 and G2, and between heater and cathode, at 200 V or so. It should resolve 0.1 µA, because a leak of a microamp or two is an early warning. That has to be the tube's leakage and not the board's or the harness's.

**Rejuvenating**

There are two actions, both selected on purpose and both logged:

1. *Restore.* G1 is driven positive with respect to one hot cathode, up to 230 V, with the current limited to a value I set between 1 and 100 mA. Each burst lasts 4 seconds at most, with a pause between bursts. The board tracks current and total charge, and ends the burst by itself when the current starts to collapse, when the dose I set is reached, or on time. The heater may be raised by up to 50 % for this.
2. *Clear a short.* One capacitor discharge through G1 to cathode, at up to 450 V, with stored energy I can set from very small up to 2 J.

The limits on time and current must hold even if the firmware hangs. I want to hold a button for the whole of either action, and letting go ends it.

**What worries me**

The guns spark during this. A cathode that was drawing 100 mA can arc to its neighbour in well under a microsecond, and every electrode is wired back to the circuit that a minute earlier was resolving a tenth of a microamp. Those measuring inputs must survive any electrode hitting any other at full voltage, and still read correctly afterwards.

A tube can also behave like a short while the restore supply is running. At 230 V and 100 mA that puts more than 20 W into whatever sets the current, for seconds at a time and on repeat.

Then there is me, changing sockets with my hands on the harness. When the lid switch opens, the harness is unplugged, the power fails or the stop button is hit, every electrode must fall below 50 V within a second and stay there, and the energy-storage capacitor must be drained too. A lamp should show that voltage is present because it is present, not because the software thinks so. USB and the front panel must be safely isolated from the electrode side.

The case is a bench box of my own, so size and board shape are open. I'd like the tube connector well away from USB, power and controls. The room is dusty and sometimes damp.

I haven't settled how the electrodes are switched (relays, solid state or a mix), how the high voltages are made, which microcontroller runs it, or whether the three guns share one meter. The tube setup charts and PC software are my job.
