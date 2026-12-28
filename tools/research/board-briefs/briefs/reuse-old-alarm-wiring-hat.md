# Raspberry Pi board for a dead burglar alarm's wiring

My house alarm died years ago, but its cabling is still good: door contacts and motion detectors, all run to a steel cabinet in the hall. I want a Raspberry Pi 4 in that cabinet to read them. The board takes eight loops of thin unshielded alarm cable, up to 30 m each way.

I'll fit two resistors inside each detector, so every loop has four conditions: closed, open, cable cut, cable shorted. The Pi must tell them apart, and still do so with corroded joints adding 100 ohms. Choose the resistor values and tell me what to buy. Changes should show within 250 ms.

The cables run beside mains wiring and up into the loft, so expect hum and the odd jolt from nearby lightning. One day I'll put 12 V on a loop terminal by mistake. None of that may reach the Pi, whose pins only take 3.3 V.

The motion detectors take 500 mA in all, passed straight on from a battery-backed 11 to 14 V supply. If a detector cable shorts all weekend, nothing should burn and the Pi should keep running and be told. The Pi has its own USB-C supply. Either supply may be on without the other.

Make it a proper HAT+ with the ID memory. It can exceed the usual outline, but keep the Pi's sockets reachable. Pluggable screw terminals, please.
