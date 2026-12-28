# 4-20 mA loop isolator that needs no power supply

Our student process rig has ground loops through the PLC. Sixteen bought isolators are beyond our budget and there's no room for more power wiring, so we want our own: one channel per board, powered only by the signal current. Off-the-shelf magnetics please: we have six weeks.

The input goes in series with a two-wire transmitter and its 24 V supply. The isolated output drives the PLC's 250 ohm input, which the loop also has to power: 5 V at 20 mA. Beyond that we can give up at most 4 V, so at 4 mA there is about 16 mW to run everything.

We need:

- Output matching input within 0.1 % of span at room temperature, one trim allowed, and 0.3 % from 10 to 45 °C.
- Faithful from 3.6 to 21.5 mA; the extremes signal sensor faults.
- Settled within 100 ms, under 10 mV peak-to-peak output ripple.
- 1.5 kV rms isolation for one minute; under 50 V in normal use.

Every microamp the circuit keeps for itself is missing from the output.

It must survive a reversed input, a shorted transmitter putting the full 24 V across it, and an open or shorted output. Cables run 50 m beside motor wiring, so expect surges.

It goes in a 12.5 mm wide printed DIN-rail housing, input terminals at one end, output at the other.
