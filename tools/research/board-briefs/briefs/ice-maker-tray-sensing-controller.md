# Ice-maker controller that checks the tray before it adds water

The ice maker in my fridge fills by the clock. When a couple of cubes stay stuck after the tray twists, it adds the same amount of water anyway, the tray overflows, and two days later I have one solid block. Replacing the tray and the original board did not cure it. I want to build a controller that looks at the tray first, and share it with others who have the same machine.

The tray is plastic with eight pockets and is twisted by a small gearmotor. I will bond a printed film to its underside with one sensing electrode per pocket, ending in a flat flexible tail about 250 mm long that bends each time the tray turns. The film is not drawn yet, so tell me what else the tail should carry. Your board sits in the motor housing at the end of the tray, takes that tail, and tells apart four states for each pocket: empty, water, ice, and a leftover piece about a third of a cube. Liquid water has a permittivity near 88. Ice is almost as high at very low frequencies, but only about 3 at hundreds of kilohertz. I estimate that a full pocket of water changes its electrode by 2 or 3 pF, and a leftover piece at high frequency by only 0.1 or 0.2 pF, on top of roughly 20 pF in the tail. Frost builds up on everything and comes and goes with defrost, so a fixed threshold will not last a week.

The cycle is: confirm every pocket is empty, open the valve, stop at four-fifths full, wait until all pockets have frozen, twist, return, check again. If something is stuck, twist again. After three tries, stop and light the fault LED. All eight pockets need reading ten times a second during the fill, since a fill of about 120 ml can take as little as five seconds; the rest of the time slow readings are fine.

What connects:

- 12 V from the fridge, 1 A at most, shared with fans and noisy when the compressor starts
- gearmotor, 12 V, 150 mA running, 600 mA stalled, both directions
- two end-of-travel switches and the bin-full feeler arm, all plain contacts
- water valve, 12 V, 5 W, on about 3 m of wire to the back of the fridge
- a 10 k NTC thermistor clipped under the tray
- a test button, two LEDs and a serial header so I can log raw readings

Flooding the kitchen is the failure I will not accept. The valve must close after 20 seconds at the latest, by something that does not depend on the software, and a processor stuck in a reset loop must not earn a fresh 20 seconds each time. One shorted transistor must not leave the water running either. The motor and valve should never run together.

It lives at -25 °C, rises above freezing in defrost, and gets wet then. The housing leaves 110 x 45 mm, with the tail entering at the tray end and all other wires at the opposite end. I will coat the board, but a film of meltwater near the electrode connector would look a lot like a full pocket.

Processor, measuring method and frequencies are yours to choose. No wireless; it is in a metal box.
