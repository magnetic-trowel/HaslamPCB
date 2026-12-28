# Inline crank and cam pickup adapter, two channels, no processor

Older engines converted to a hobby ECU often keep their original variable-reluctance crank and cam pickups. The ECU's own input circuit then loses sync while cranking at 200 rpm, or misfires close to 7000 rpm. This adapter splices into the harness near the ECU and gives it two clean 5 V logic edges instead. Owners fit it themselves, seal it in heat-shrink and never adjust it: no firmware, no trimmers.

**Pickup inputs (two, identical)**

- Two-wire coil, 400 to 1450 ohms, neither side grounded at the engine. Up to 3 m of twisted pair, usually without a shield, tied into the same loom as the ignition coil wiring.
- Amplitude rises with speed and varies widely between pickups and air gaps. The weakest give about 40 mV peak at slow cranking, the strongest up to 50 V peak at the top end; 0.6 V is typical at idle.
- Crank wheel is typically 60-2, so 200 teeth/s when cranking and 7000 teeth/s at 7000 rpm. The cam wheel may have a single tooth, which means one pulse every 0.6 s during cranking.
- An unplugged or broken pickup must give a quiet output, not a stream of noise edges.

**Timing**

- The falling output edge marks the steep zero crossing as the tooth passes the sensor. The other crossing, out between teeth, wanders and must never produce that edge. Installers swap the two pickup wires to get the polarity right.
- Marked edge within 0.5 crank degree of the true crossing while cranking, and within 0.25 degree from idle to 7000 rpm. One degree is 24 µs at the top, so a fixed delay counts as error too.
- No missed or extra edges at the two-tooth gap, where the signal goes quiet and the next tooth comes back larger than its neighbours.

**Outputs**

- One per channel, 0 to 5 V, on up to 1 m of wire. Some ECUs add their own pull-up, as strong as 1 kohm to 5 V.
- Survive a short to ground or to battery indefinitely.

**Supply**

- Switched 12 V from the vehicle: 9 to 16 V running, dips to 6 V as the starter engages, and it must keep working through the dip. Survive reversed battery, a 24 V jump start, and the usual alternator and inductive transients. Under 30 mA in total.

**Physical**

- No connectors: ten or fewer soldered wires, power and outputs at one end, pickups at the other, with some way for the wires to be held so vibration does not work the joints.
- Must slide into 25 mm heat-shrink, so no more than 18 mm wide and about 50 mm long, with low parts. Two layers preferred.
- Under-dash or engine-bay bulkhead, -40 to 105 °C, and no airflow once it is sealed.

**Where these go wrong**

Fixed hysteresis large enough to ignore ignition noise at 5000 rpm is larger than the entire cranking signal; small enough for cranking, it fires on every spark. Filtering is the other temptation, but whatever delay it adds is a larger angle the faster the engine turns. And at redline the input circuit has to absorb a 50 V swing continuously, in a sealed sleeve.

A dedicated reluctor interface chip or a circuit built from comparators are both acceptable, provided the parts are in normal production. Hall sensors, tooth decoding and ignition outputs are not wanted.
