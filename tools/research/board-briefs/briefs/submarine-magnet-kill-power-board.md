# Thruster kill switch and power board, student submarine

Goes in our competition AUV, between battery and eight thruster controllers. A diver pulls a magnet off the outside of the hull and all propulsion loses battery power. The computer stays up.

**In:** 4S lithium pack, 12 to 16.8 V, fused at the pack.

**Out:**
- 8 thruster controllers, 12 A each at full thrust, 1000 µF capacitance each
- computer, raw battery voltage, 4 A
- 5 V, 5 A for cameras and sensors

All thrusters flat out: 100 A, 10 s bursts. Cruise: 40 A for 30 minutes. Each output needs its own fault protection.

**Kill:**
- magnet present: may run; gone: off within 100 ms
- sensed through 10 mm of acrylic, magnet ours to choose
- hardware only
- no single failed part may leave thrusters powered
- putting the magnet back does nothing until the computer sends a fresh arm command; same after power-up
- thruster rail under 5 V within 1 s, or props still turn

**CAN to the computer:** arm command in; pack voltage, current per thruster, kill state out.

**Watch:** 100 A passes centimetres from the magnetic sensors and must not mimic the magnet. Arming into 8 mF must not dip the computer supply. No airflow, 35 °C inside; heat leaves through one aluminium end cap.

Lies flat in a 150 mm inside-diameter tube, 160 mm long at most. Rest is yours.
