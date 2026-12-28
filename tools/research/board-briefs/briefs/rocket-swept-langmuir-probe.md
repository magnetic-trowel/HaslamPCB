# Swept Langmuir probe electronics for a student sounding rocket

We will fly a conducting sphere on a boom through the ionosphere for six minutes to get electron density and temperature. This board biases it, measures the current and sends the data out.

The bias sweeps from -3 to +8 V relative to the payload skin in 20 ms, in steps no coarser than 20 mV. For the next 20 ms the sphere is released and we record its floating potential, drawing less than 100 pA. Then repeat.

Ion current on the negative side is 5 to 500 nA. Electron current reaches 100 µA with the opposite sign. We need both within one sweep, without a gap in the curve, with errors below 0.5 nA near zero and 1 % of reading above 50 nA. Sample the actual probe voltage together with the current.

The measuring node moves at 550 V/s, so each picofarad to anything stationary adds 0.55 nA of false current. We'll subtract the sphere's own few, but it sits on 1 m of triaxial cable, roughly 100 pF.

Power is the rocket bus, 22 to 34 V, at most 3 W. Bus and telemetry must both be isolated from the skin, which is our plasma reference. Data leaves over RS-422 at 2 Mbit/s, with a full copy on board.

Expect launch vibration, then vacuum. The converter shares this board with the nanoamp input. Component choices are yours.
