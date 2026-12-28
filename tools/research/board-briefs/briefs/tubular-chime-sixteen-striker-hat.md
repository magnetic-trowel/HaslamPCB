# Raspberry Pi board that strikes sixteen tubular chimes

Sixteen tubular chimes hang on a frame in a village hall, each with a small solenoid hammer behind it. A Raspberry Pi 4 in a box on the frame plays hymns, clock quarters and whatever the children compose. I need the board between the Pi and the hammers. Above all, a software crash must never leave a hammer pressed on a tube with its coil cooking.

**Hammers**
- Sixteen solenoids, 24 V, 1 A, about 24 ohms and 100 mH, built for short knocks. Left on, one is too hot to touch in a minute or so.
- Loudness is set by pulse length, 5 ms for a whisper to 30 ms for full strength, repeatable to half a millisecond even while Linux is busy with something else.
- The hammer has to fall back at once. If current lingers in the coil, the felt rests on the tube and deadens the note, so it should be gone within 5 ms of the pulse ending.
- Leads are 2 m of ordinary two-core cable, in pluggable screw terminals.

**Power**
- A 24 V, 5 A desktop brick feeds the hammers. At most four fire together, up to four times a second.
- The Pi has its own USB-C supply. Neither may power the other.

**Control**
- Our Python software says which notes to strike and how hard.
- Whatever it asks for, the board itself must end every strike by 50 ms, even if the program or the whole Pi freezes.
- The 24 V will often be on while the Pi is off, booting, or halted with only its 5 V alive. Nothing may twitch then.

**Fit**
- It plugs onto the 40-pin header and may be up to 100 x 100 mm. I don't need the HAT ID chip, but leave its two pins alone. The Pi's USB, network and power sockets must stay usable, and there is a small heatsink with a fan on the processor.

The thing I'd worry about is a row of inductive kicks, an amp each, arriving on a board that sits directly over a computer. Our first attempt, on relay modules, rebooted the Pi about once an evening.

Two layers, please.
