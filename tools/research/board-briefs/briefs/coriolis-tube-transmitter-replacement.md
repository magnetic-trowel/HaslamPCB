# Replacement electronics for a second-hand Coriolis flow sensor

The twin-tube Coriolis sensor on my bench came out of a dairy for almost nothing, because its transmitter was dead and the maker wants more for a new one than I paid for my 1,000 litre brew kettle. The steel is perfect. I'd like a board that brings it back to life, so I can meter wort into the fermenter by mass and check its density on the way. Other small brewers have the same scrap on a shelf, so it should cope with similar sensors after changing settings.

What comes out of the sensor, on a 3 m multicore cable:

- a drive coil, about 15 Ω (others run from 6 to 30 Ω)
- two pickoff coils, inlet and outlet, about 70 Ω each, giving roughly 200 mV peak sine waves when the tubes are swinging properly
- a three-wire PT100 on the tube

The tubes ring at 110 Hz full of water and nearer 130 Hz empty. The board has to find that resonance by itself from cold, keep the tubes swinging at a steady amplitude, and measure how far one pickoff lags the other. That lag is the mass flow. The frequency gives density, and the PT100 corrects for the tubes softening as they warm.

On mine, full flow of 1,000 kg/h is a lag of about 60 µs. I want 0.2 % of reading down to a tenth of that, which means the zero can't wander by more than 5 ns between a 10 °C morning and a 40 °C brewhouse. So the two pickoff channels must stay matched to a few nanoseconds, filters included. The other thing that scares me is the drive current: less than a microvolt of it, at the wrong phase, leaking into one pickoff reads as beer that isn't there, and all these wires share a cable and a board. Density to 0.001 g/cm³ is plenty.

Normal drive is around 20 mA, but when CO2 or air comes through, damping shoots up and it may take 150 mA to keep going. If it does stall, it should admit it and restart within ten seconds. Please also hold the swing below about twice normal by some means that doesn't rely on software, because a runaway loop can crack the tubes.

Supply is the 24 V in my control panel, really 20 to 28 V, shared with solenoid valves and a pump inverter. The PLC gets a pulse output (open collector type, 30 V, 50 mA, up to 1 kHz) and a 4-20 mA output that the board powers, into as much as 500 Ω. The sensor body is bolted to earthed pipework, so both outputs need isolating from the measuring side. A USB-C port is for setup, zeroing and logging; the laptop may be on its charger and earthed too, and plugging it in must not move the reading.

It goes in a DIN rail box, up to 150 x 100 mm, with the sensor cable at one end and power and outputs at the other. One flow figure a second is fine. The processor, converters and drive method are your choice, and four layers is fine. This is for beer in an ordinary room: nobody should put it in a solvent or biodiesel area, and I don't expect explosion protection.
