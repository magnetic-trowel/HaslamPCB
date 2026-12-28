# pH probe board for a hydroponics tank, on Qwiic

For my final-year project I'm automating a small lettuce system: two nutrient tanks, a microcontroller board and a chain of Qwiic sensors. The cheap pH board I started with was fine in a beaker. In the tank its reading jumped whenever the circulation pump ran, and it jumped again when I put a second probe in the same water.

I'd like a board that takes one ordinary glass pH electrode on a BNC socket and reports its voltage over I2C. The probe side must be electrically isolated from the Qwiic side, power included, so that two of these boards can share one tank and one bus without affecting each other. This is to stop stray currents through the water, not to protect anyone from mains.

What I know about the signal:

- About 59 mV per pH unit at 25 °C, zero near pH 7, either polarity. I want the full 0 to 14 range, even though lettuce lives around 6.
- The electrode can be as much as 500 megohms, on 1 m of coax.
- After I calibrate in two buffers, the board's share of the error should stay under 0.02 pH, or 1.2 mV. Through 500 megohms that is only 2.4 pA, for everything that touches the input.

That last figure worries me. A constant error calibrates out, but one that follows the humidity doesn't, and this will live in a splash-proof box in a grow tent at 18 to 32 °C where the air is always damp. People also plug probes in after walking across a carpet, so the input needs to survive static without the protection itself leaking.

One reading a second is plenty. Pump hum at 50 or 60 Hz should not show.

Qwiic supplies 3.3 V, shared with the other sensors, so please stay under 40 mA. I want two Qwiic sockets for chaining, and a way to set at least two addresses. The isolated supply will be switching a few centimetres from the most sensitive node.

BNC at one end, Qwiic at the other. My code will do calibration and temperature correction, using a separate water thermometer. Two layers and hand-solderable packages please; I'll assemble the first few myself.
