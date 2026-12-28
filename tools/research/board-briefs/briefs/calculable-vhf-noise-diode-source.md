# Calculable noise source with a 2D3B vacuum diode

Measuring receiver noise figures takes a calibrated noise head our student team can't afford. A saturated vacuum diode's noise follows from its DC current. We've bought four surplus 2D3B tubes, which we'll solder in ourselves: glass, up to 38 mm long and 10.2 mm wide, with four 0.4 mm wires from one end, in order anode, filament, filament, anode.

We need one board that holds the anode current at a knob setting from 1 to 5 mA by controlling the filament. Into 50 ohms that is 0 to 7 dB ENR. We want it right to 0.3 dB from 200 kHz to 200 MHz, with output return loss of 20 dB or better, hot or cold. A pair of sockets lets us read the anode current on a multimeter, to 1 %.

The anode runs near its 150 V maximum. The filament is rated 2.2 V, 110 mA and must never exceed that, even switching on. It responds slowly and emission climbs steeply with heat. Input is a 12 V, 1 A wall adapter.

At full output we're making about 1 µV in a 1 MHz bandwidth, so any converter ripple there looks like noise. And when a filament breaks, it can fall against the anode. That must not kill the borrowed spectrum analyzer on the output SMA, rated 100 mW.

Two layers and common parts, please.
