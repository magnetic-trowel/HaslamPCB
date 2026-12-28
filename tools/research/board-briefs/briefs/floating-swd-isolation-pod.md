# Isolated SWD pod for debugging the top half of a live inverter

On some motor inverters I work on, the controller chip rides on the switching node: its ground jumps between the bottom and top of an 800 V DC bus, at up to 50 kV/µs. As soon as the bridge runs, my debugger drops out. I want a small pod in the debug lead that keeps the link up.

Probe side: standard 10-pin 1.27 mm Cortex debug header, 3.3 V signals. Pod power is 5 V from a USB-C socket on that side. Target side: the same header on a lead of 10 cm or less. Targets run at 1.8 to 5 V, and the pod may take only a few microamps from their reference pin.

It must carry SWDIO, SWCLK, SWO and reset. I need 5 MHz clock without errors; 10 MHz would be welcome. SWDIO goes both ways and my probes don't signal which, so the pod must work that out.

At that slew rate every picofarad across the gap passes 50 mA into my probe's ground. Count whatever feeds power to the target side too.

My hands are on the laptop at the other end: reinforced insulation for 800 V working. If the pod loses power, the target must keep running and not be reset.

A power light on each side, please. Plastic box, probe one end, target the other.
