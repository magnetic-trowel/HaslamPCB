# Trailer lamp converter for the workshop class

My vehicle-electrics students will each build one for a real trailer. It joins a European tow car, with separate stop, left and right wires, to an American trailer whose stop and indicator share a bulb on each side.

No processor, no setup. With the brake off, each side follows its indicator. With the brake on, both sides light, and an indicating side still flashes.

Each side drives two 21 W bulbs or a small LED lamp, so nearly 4 A per side with the engine running and several times that into cold filaments. A shorted or wet trailer socket must not kill the board. The car's left and right tail wires feed one trailer tail wire, 2 A; some German cars light one side alone when parked, and neither wire may feed back into the other.

Power is the car's permanent 12 V feed, fused at 15 A, plus ground. With all lamps off it should draw under 100 µA. Expect car transients, and a student swapping battery and ground.

Newer cars send sub-millisecond test pulses down lamp wires, or dim lamps by switching them at 100 Hz. Neither should make LED brake or turn lamps flicker or confuse the logic.

It sits inline in the harness, wires soldered to the board and the whole thing potted, so heat leaves only through resin. Keep it slim, cheap and solderable by beginners.
