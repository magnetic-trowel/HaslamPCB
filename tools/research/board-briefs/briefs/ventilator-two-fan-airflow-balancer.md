# Airflow balancing controller for my heat-recovery ventilator

The house is tight, and when the ventilator's two fans drift apart it either pulls icy air in around the windows or pushes damp air into the walls. I'd like a board that keeps both airflows equal.

**Airflow**

Each fan has a measuring ring at its inlet with two 4 mm hoses. A ring gives about 100 Pa at 250 m³/h and falls with the square of flow, so about 6 Pa at the 60 m³/h night setting. I want the two mass flows within 5 % of each other from 120 m³/h up and within 10 % at night, even with freezing air in one. Sensirion SDP8xx sensors, or anything as good near zero, on the board. The exhaust air is close to saturated, and these sensors pass a little air through themselves, so water must not run down a hose and settle in one.

**Fans and damper**

- Two mains EC fans, each with a 0-10 V speed input, an open-collector tach output and its own control common. The commons are not tied together, and I measure a few volts of 50 Hz hash between them. My last controller joined them, and the airflow wandered.
- One 24 V DC damper motor, 300 mA, reversed by polarity, with its own end switches. It recirculates house air to thaw the core.

**Temperatures and frost**

Four 10 kΩ (B 3950) thermistors on 2 m leads, one in each air stream, good to 0.5 °C from -30 to 40 °C. The exhaust leaving the core shows icing.

**Power and controls**

24 V DC from the ventilator, really 20 to 28 V, with 500 mA available including the damper. It needs a dry-contact boost input from the bathroom and RS-485 Modbus to the house controller 20 m away.

**Where it goes**

In the ventilator's electrical compartment, on standoffs, at most 130 x 90 mm and 60 mm tall including hose bends. Hoses arrive from the left and wiring from the bottom. The fans' mains terminals are there too, but none comes onto your board. It sees 5 to 45 °C. If the processor hangs, both fans should drop to a low, equal speed, never one running alone.

Processor, isolation and supplies are your call.
