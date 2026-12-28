# Drift tube mainboard for a teaching ion mobility spectrometer

A university chemistry laboratory wants to build several ion mobility instruments for work on solvents, flavours and food spoilage. Ions are released in short packets into dry air at atmospheric pressure, drift 10 cm down an electric field, and arrive at a collector sorted by mobility. In this design the circuit board is also the floor of the drift channel, so its copper creates the field. Students will operate it; a technician will assemble it.

**What the board must be**

- The floor of a straight channel, 10 cm from ion gate to collector, 15 mm wide and 10 mm high, carrying strip electrodes that produce an even field of 350 V/cm. That puts 3.5 kV between gate and collector end, with the collector end at ground.
- The source of the same stepped voltages for a plain electrode lid, which mirrors the floor and rests on contacts along the channel. That lid, the PTFE side walls and gas fittings are not part of this job.
- Home for the gate pulser, collector amplifier, digitiser and USB interface, all outside the gas channel.

**Off the board**

- A laboratory high-voltage supply, adjustable to 4 kV positive and limited to 1 mA, on a flying lead. It has up to 4 V of ripple, from 1 kHz upwards. About 500 V of it is dropped ahead of the gate, across a source region about 15 mm long, which this floor also has to carry.
- A corona needle (non-radioactive) with its own supply.
- A wire-grid ion gate mounted across the channel, two terminals, up to 50 pF between them.
- A collector plate behind a screening grid, on a connection a few millimetres long.

**Ion gate**

- Closed: 70 V between its two wire sets. Open: both at the local drift potential, about 3.5 kV.
- Open pulses of 100 to 500 µs, adjustable, up to 25 per second, with edges faster than 2 µs.
- Timing jitter between gate opening and the digitiser record below 1 µs.
- How drive and power reach a circuit sitting at 3.5 kV DC is the designer's choice. Whatever crosses that gap will see the full voltage for whole teaching days, over years.

**Collector signal**

- Peaks from about 20 pA to 1 nA, 200 µs or so wide; the usual record is 40 ms long.
- 10 kHz bandwidth, input noise below 3 pA RMS in that bandwidth, full scale at least 2 nA.
- Sampling at 100 kS/s or faster, 16 bits. Up to 1000 sweeps are averaged, in the instrument or on the computer.
- Averaging removes random noise but keeps anything that repeats with the gate. Disturbance from the gate edges must have settled to below 5 pA within 1 ms.

**Supporting functions**

- Measure channel gas temperature to 1 °C and pressure to 2 hPa, because mobility is corrected for both.
- Measure the applied high voltage to 0.5 %.
- USB to a laptop for control and data. The microcontroller is open.
- Power from a 12 V plug-top supply, 500 mA at most.

**Safety and survival**

- Opening the lid must, in hardware, stop the gate and open a contact in the external supply's low-voltage interlock loop. With the supply off, everything on the board must fall below 50 V within 2 seconds, with a lamp showing when it has not.
- A flashover anywhere along the channel must not destroy the collector amplifier or reach the laptop.

**Where earlier attempts failed**

The first home-made version had three faults. Fingerprints and flux residue let current creep over the surface from the strips to the collector, and the baseline wandered with the weather (from 3.5 kV, even a thousand gigohms passes 3.5 nA). Ripple on the high-voltage supply coupled from the last strips into the collector and looked like chemistry. Bare laminate between the strips charged up and slowly bent the ion path. All three are properties of the board as much as of the circuit.

The field along the middle of the channel should be uniform to about 2 %. The number and spacing of strips are open, as is the divider, provided surface leakage does not upset it. The channel must be cleanable with isopropanol and tolerate 60 °C while being purged. Keep parts that outgas or trap solvent out of the gas space. The board may be up to 200 x 100 mm; four layers are acceptable.
