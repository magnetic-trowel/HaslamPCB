# Capacitance-versus-bias tracer, 0 to 400 V

Every converter I design depends on the output capacitance of a MOSFET, and every datasheet gives it as a small logarithmic plot of a typical part. I want a bench instrument that takes the actual device, steps a DC bias across it from 0 to 400 V, and measures small-signal capacitance at each step. A PC on USB draws the curve.

The range is the first difficulty. A large superjunction transistor can be tens of nanofarads at zero volts and a few hundred picofarads at 100 V; a varactor ends up at a few picofarads. I want 3 pF to 30 nF, covered within a single sweep without my intervention. Accuracy of 2 % plus 0.2 pF from 10 pF to 10 nF would satisfy me, relaxing to 5 % plus 0.2 pF at the extremes.

Excitation must stay small, 50 mV rms or less across the part, because the curve is steep near zero bias. Offer 100 kHz and 1 MHz. At 3 pF, 1 MHz and 50 mV the current is only about 1 uA; at the other end the part is a few ohms. I want in-phase and quadrature results so that series resistance is reported separately.

The part plugs into a fixture on the board with three contacts, plus a guard:

- High: drain or cathode, carrying the bias.
- Low: source or anode, held near ground potential.
- Gate: also held near ground.

From one insertion the instrument should take output capacitance (gate and source measured together) and reverse-transfer capacitance (gate alone measured, source on guard). The second often falls below 3 pF at high bias; plot it anyway, marked as out of range.

I need to fit TO-220 and TO-247 leads, small axial and radial parts, and little adapter cards for surface-mount devices. Stray capacitance between High and Low should be under 1 pF before an open correction, and it must be stable.

Bias needs 0.1 V resolution below 20 V, where all the interesting curvature is, and 1 V above. What I plot against has to be the voltage at the part, within 1 % or 0.2 V, whichever is larger. A device leaking 10 uA will otherwise drop a good part of the bias in whatever impedance feeds it. A 60-point sweep should finish in about two minutes with settling included. The bias supply never needs to deliver more than 1 mA.

Now the unpleasant case. Sooner or later a part breaks down at 380 V. Everything stored in the coupling and bias capacitors then heads for an amplifier built to look at microamps. It has to survive that repeatedly, and the sweep should stop and report the voltage. The 400 V is also made in the same box, and its ripple arrives on exactly the node being measured.

The operator puts fingers where the 400 V was. A hinged lid covers the fixture. Opening it must remove the bias and bring the fixture below 50 V within a second without firmware being involved, and a clear indicator should show when it is not safe. Keep the stored energy as low as the measurement allows.

Power is the same USB port, 5 V at 500 mA. The instrument sits on a desk at room temperature in a plastic or metal case; tell me if the metal one is needed. Processor, detector architecture and range switching are open, but please provide for open, short and known-capacitor calibration, stored in the instrument.
