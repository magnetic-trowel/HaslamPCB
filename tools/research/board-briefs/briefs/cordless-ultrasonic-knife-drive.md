# Drive board for a cordless ultrasonic knife

I used a mains ultrasonic cutter for years to trim 3D prints and cut foam board, until its control box died. The maker is gone and the board was potted. The replacement should have no cord at all: cells, electronics and transducer in one body I can hold like a small torch.

The transducer is the usual bolted stack of piezo rings with a horn and a clamp for a snap-off blade. What I know about it, part measured, part from a similar one:

| | |
|---|---|
| Resonance | about 40 kHz, 38.5 to 41.5 with different blades and as it warms |
| Static capacitance | 3.8 nF |
| Resistance at resonance | about 20 ohm in free air, 300 or more when the blade is buried |
| Limits | 400 V peak to peak, 2 A peak to peak |

Blade amplitude follows the current through the *mechanical* branch, not the total current, and I want that amplitude steady. At the setting I like, which can be full scale, it is 0.3 A rms. In free air that takes a couple of watts and a few volts. Leaning into a piece of ABS it takes about 30 W and 100 V rms. So the drive voltage has to travel over a wide range, quickly, without the blade either stalling in the cut or screaming when it breaks through. Give me a knob or two buttons for amplitude, from about 30 % up to full.

Now the bit that defeated my breadboards. In free air the resonance is only some tens of hertz wide, and a frequency step of 10 Hz is already clumsy; think 5 Hz or finer. Swap the blade and it moves by a few hundred. Press hard and it drops and goes broad, while the static capacitance keeps drawing its own current, a quarter turn out of phase and by then a third of the useful part or more. My loop followed the phase of the total current. It was lovely in air, and under load it wandered off, sat well off resonance and cooked the output transistors. The board needs to know what the mechanical branch is doing, find the resonance again after a blade change in under half a second, and shut down cleanly if it can't find it or if the blade is loose, cracked or missing. There are other resonances nearby which it must not adopt.

Power is two 18650 high-drain cells in series, 6.0 to 8.4 V under load. I'd accept about 80 % efficiency from cells to transducer, so the peak draw is over 6 A from a flat pack, and the average in real use is more like 2 A. I'm hoping for 45 minutes of actual cutting. Charge it from an ordinary 5 V USB-C supply; overnight is fine. The two cells need to stay balanced and be protected, and the knife must not run while charging. Six months in a drawer shouldn't kill the cells.

The cells lie end to end along the handle and the board lies right alongside them, so it can be 28 mm wide and 130 mm long at most, with 14 mm for parts on the outer face and only 2 mm on the face toward the cells. The transducer leads leave at the front, USB comes in at the back, and the grip switch and amplitude control are on the outer face near the front. That puts several hundred volts a few millimetres from the metal can of a lithium cell, in something I hold in my hand and which will fill up with plastic dust.

There's no airflow either. At worst it averages 12 W at the blade, which leaves about 3 W inside a plastic handle, and I'd like the outside to stay below 48 °C in a 25 °C room. Put a temperature sensor where it matters on the board and an input for one glued to the transducer, which goes off tune and then loses its polarisation if it's cooked.

The blade cuts skin just as well as ABS. Running should take two things, a squeeze of the grip and a separate arm button, and letting go must stop the drive in hardware even if the firmware has hung. A disconnected transducer also has to be safe, because an unloaded resonant output can climb a long way past 400 V by itself. The stack also makes its own voltage when heated or knocked, so its leads shouldn't bite me when I change the front end.

Any microcontroller, as long as I can reflash it over USB and, with charging held off, log frequency, current and phase live while I tune it. Topology is open: how the voltage is made, how it's varied, whether the static capacitance is tuned out or measured out. If you need a custom-wound transformer or inductor, keep it to a standard core and bobbin I can wind at home, and give me the winding details. Four layers is fine.
