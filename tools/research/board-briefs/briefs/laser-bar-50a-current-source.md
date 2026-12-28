# 50 A current source for a single laser diode bar

The laser diode bar in a soldering head drops 1.8 to 2.2 V, runs at up to 50 A and costs far more than any board that drives it. It is destroyed by microseconds of overcurrent or by about a volt of reverse bias. The source must be incapable of a spike.

It runs from a 12 V, 15 A bench supply. The bar sits on an electrically isolated mount on 30 cm of heavy lead. The old controller supplies the setpoint as 0 to 5 V for 0 to 50 A, and the current should follow a 5 to 50 A sine at 10 kHz. Return a current monitor on the same scale.

Ripple in the bar should stay below 500 mA peak to peak, and overshoot below 1 % on any step. The usual cure, a large output capacitor, is dangerous here: when a lead loosens and touches again, whatever the capacitor holds goes into the bar.

The bar must sit shorted through switch-on, switch-off and loss of the 12 V. An open lead or an opened interlock (door, water flow and key, all dry contacts) must short it too, and latch until someone presses reset. None of that may depend on software. A screwdriver-set ceiling should override the setpoint.

The board can bolt to the water-cooled plate, which stays below 35 °C.
