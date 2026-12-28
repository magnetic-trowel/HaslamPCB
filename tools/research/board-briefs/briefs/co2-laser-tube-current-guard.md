# Tube guard for our club's 40 W CO2 laser cutter

Our laser shows power only as a percentage, and members have burned out two tubes. I want a board that shows real milliamps and stops the laser when something is wrong.

It goes into the tube's low-voltage return wire, between the tube and the laser supply's L- terminal. Range is 0 to 30 mA, good to 0.5 mA, averaged over about 0.1 s. Other connections:

- lid switch, a closed contact when shut
- water flow sensor, 5 V Hall pulses
- 10k thermistor in the coolant
- the laser supply's 5 V protection loop, a few milliamps, closed to allow firing
- small display, reset button
- 5 V from its own USB wall adapter

High current, low flow, warm water or an open lid must each open the loop within 100 ms (one second for both water faults), with the processor crashed or absent. Losing 5 V or a sensor wire must stop it too. Trip points are set by screwdriver. The processor only displays, and logs tube hours and trips.

The danger is that return wire. It sits near ground only while connected; the supply behind it makes around 20 kV. No single failed part or loose plug on our board may leave it open, and a member touching the display or USB lead must stay safe. The tube also strikes with a sharp arc.
