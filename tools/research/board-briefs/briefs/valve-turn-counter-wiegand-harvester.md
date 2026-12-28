# Turn counter for hand-operated valves that never needs a battery

The position counters on our 200 or so large gate valves have backup batteries. Every outage we find some dead and send someone to count turns by hand, 30 to 400 of them from open to shut. I want a counter that stays right through years without power, however often the wheel is turned.

A two-pole magnet on the handwheel shaft end turns above the board, and the reversing field trips a Wiegand sensor twice per turn. Ordinary ones give only 100 to 150 nJ, so ours is a multi-wire harvester type, a coil 21 mm long and 7.5 mm across, soldered to the board. Into a matched 1.6 kilohm load it gives about 9 µJ per reversal, split over some 25 pulses; polarity swaps with each reversal. Open circuit is perhaps 12 V. The wires flip a few degrees apart, so at 1 rpm the train can last a second or more. The fastest we turn is 300 rpm.

From each train, starting from nothing, the board has to wake, work out the direction and update a stored count. Direction is where our trial unit failed. People rock a stiff valve, and it counted every rock. If the wheel stops halfway through a train I accept the count catching up at the next one, but never a corrupted number or a turn lost for good.

When the plant is live, 24 V DC (18 to 30 V, with the usual surges) arrives with an RS-485 pair on up to 300 m of cable. The board then answers Modbus RTU with the count and a fault flag, and accepts a zero command. Power coming or going mid-turn must not cost a count, and a dead cable must not drain the harvested side.

It goes in a round aluminium cap, so a disc of 50 mm at most, with the sensor across the centre facing the magnet about 5 mm away and a four-way cable terminal towards the rim. Steel near the sensor upsets its triggering. Outdoors, -20 to 70 °C, coated after test.

Direction sensing, memory and processor are your decisions. I need to test the harvesting side on the bench without the meter starving it.
