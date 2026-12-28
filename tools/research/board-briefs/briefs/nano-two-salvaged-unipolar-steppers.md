# Nano board for two stepper motors out of dead printers

Our repair café has a crate of stepper motors from old printers and scanners, nearly all with five or six wires. The little driver modules everyone sells need separate windings, so a five-wire motor, with its centre taps joined inside, is useless to them. I want a board that puts these motors back to work on plotters, turntables and window displays: two motors, an Arduino Nano in a socket, sketches loaded over its own USB.

**Motors.** Unknown, mostly. Windings measure anywhere from 5 to 50 ohms and up to about 10 mH, and want between 0.2 and 1 A each. So each motor needs its own current adjustment, with somewhere to put a meter and read the setting before a motor is connected. Two windings per motor may be on at once. Full and half steps will do, up to 600 full steps a second from the better ones.

**Supply.** One 24 V, 2 A printer brick feeds everything, Nano included. A 5 ohm motor straight on 24 V would burn, and dropping the extra in resistors would need twice what the brick can give, so the current has to be held some other way.

**What killed the last one.** I used bare transistors and they died one by one. Then I put a plain diode across each half winding; the transistors lived, but the motors lost their strength above a crawl. The two halves are wound together, so an "off" transistor sees about twice the supply, plus a spike. I want the current gone quickly at each step without anything breaking down, and whatever absorbs that energy mustn't cook.

**Rules of the house**

- Through-hole parts only, chips in sockets. We build it with visitors and mend it ourselves.
- Screw terminals for motors and power, taking six wires per motor.
- Two end-stop switches.
- All windings off while the Nano resets or is missing.
- Survive the supply connected backwards.
