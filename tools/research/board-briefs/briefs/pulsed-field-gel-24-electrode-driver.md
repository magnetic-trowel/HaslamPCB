# 24-electrode field driver for pulsed-field DNA gels

**Purpose.** Drive a hexagonal gel tank so that the electric field across it is uniform and its direction can be switched electronically. Replaces a turntable rig in a teaching and strain-typing lab. Runs last 12 to 24 h, unattended.

**Tank.** 24 platinum wire electrodes, four per side, 33 cm between opposite sides. Buffer is 0.5x TBE at 12 to 14 °C, about 15 mm deep, conductivity 0.5 mS/cm.

**Outputs**
- Field up to 6 V/cm in any direction. That is 200 V between opposite sides, 230 V corner to corner.
- Each electrode held at its own computed voltage, within 2 V, whichever way its current flows.
- Expected current at 6 V/cm: 22 mA at the busiest electrodes, about 170 mA through the bath. Design for 40 mA per electrode, source or sink, with a hard limit not far above.
- Direction alternates between two programmed angles (typically 120° apart), dwell 0.5 to 120 s, ramped over the run. New pattern settled within 20 ms, all electrodes changing together.
- Per-electrode voltage and current readback, 1 mA resolution. A broken wire or a bubble on an electrode must be reported by number.

All 24 electrodes define the field. One that floats, or can only source, gets dragged off its value by its neighbours and the lanes bend.

**Supply**
- High voltage: the lab's electrophoresis power pack, set between 260 and 300 V DC, floating output, 400 mA, on 4 mm shrouded banana leads.
- Everything else: 24 V DC, 2 A desktop adapter.

**Heat.** The bath takes about 26 W at full field. With the pack at 300 V a linear output stage burns about the same again on the board, and not evenly. Any channel can be the hot one, depending on field angle. A fan is allowed. Lab up to 30 °C.

**Control**
- Runs a stored protocol without a PC. USB for loading protocols and logging.
- Header for a small display and an encoder.
- Buffer temperature from a thermistor in the tank. The probe sheath has failed before, so treat its wires as connected to the high-voltage bath.
- Switched 24 V, 1 A chiller pump output.
- After a power dip: electrodes stay off, run marked as interrupted.

**Safety**
- The user puts wet hands in this tank. Bath side needs reinforced insulation from USB, 24 V, controls and chassis.
- Lid interlock with two switches. Either one opening disconnects the high voltage in hardware, and the electrodes are below 60 V within 0.5 s.
- Buffer does get spilled. Trip if resistance from the bath circuit to earth drops below about 125 kΩ (2 mA at 250 V). The supply floats, so a first leak will not show up by itself.
- A controller hang or a failed output stage must also end in a trip.

**Mechanical.** Sits in a ventilated box behind the tank, above the bench. Electrode wires (24, up to 40 cm, on pluggable connectors) leave on one long edge towards the tank. Pack, 24 V, USB and controls on the opposite edge. No more than 220 x 160 mm. Salty damp air; the board gets coated, the connectors do not.

**Open.** Output stage type, how voltages are set and sensed on the high-voltage side, where the isolation barrier goes, processor, heatsinking.
