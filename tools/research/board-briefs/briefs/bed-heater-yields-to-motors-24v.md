# Bed heater that backs off when the motors need the power

A small gluing machine on our packing line has a 24 V, 5 A desktop power brick, three stepper motors and an 80 W heated bed. On cold mornings the bed is on full when the motors all accelerate, the brick goes into overload, everything drops out and the operator has to home it again. The bed alone is 3.3 A and the motors take 1 to 3 A. There's no room for a bigger brick, and the bed doesn't care if it warms a bit slower.

I want a board that sits between the brick, the machine and the bed. It passes the machine's 24 V straight through, watches the total, and holds back only the bed so that the brick never has to give more than 4.8 A. Whatever the motors leave over, the bed should get. If they take 3 A, that is still about 43 W.

I tried chopping the bed on and off with a big transistor. The average came out right, but the brick still saw the full 3.3 A on every pulse, and the motors buzzed along with it. So what the brick sees has to be a smooth, reduced draw, not an average. I'd like less than 100 mV of ripple from the heater side on the machine's 24 V. Burning off the difference in a transistor is no good either: that's up to 20 W in a closed cover that already reaches 45 °C.

The motors ramp up in a few milliseconds, so the bed has to give way within one. It can come back more gently.

The machine's controller already switches the bed for temperature, with an output that pulls to 0 V, a few times a second at most. That stays in charge: no request, no heat, and none if its wire falls off. Whatever the bed is doing, the machine's own 24 V stays on.

Screw terminals for brick, machine and bed, good for 1.5 mm² wire. One light for "heating" and one for "holding back" so the operator knows why warm-up is slow. No fan, and nothing to program if you can avoid it.
