# Protector and fuel gauge for the fold of a 250 mAh pouch cell

For a slim stylus and a wrist sensor.

**Cell side**
- One 4.2 V lithium pouch, 250 mAh, 20 mm wide, 5 mm thick
- Cell tabs (3 mm wide, spacing to suit you) are spot-welded to metal tabs on the soldered board; the cell is live from the first weld

**Host side**
- 25 mm lead: battery plus and minus, I2C at 1.8 V from a host that is often off
- Charge at 125 mA; load averages 10 mA with 400 mA bursts

**Protection, with no help from the host**
- Cell never above 4.30 V
- Disconnect near 2.8 V, then under 1 µA
- Overload trips at about 1 A; a dead short is harmless and recovers
- No charging below 0 or above 45 °C cell temperature

**Gauge**
- State of charge within 5 % over a full discharge. A constant 0.5 mA error uses all of that.
- Typically 20 µA host asleep, 5 µA in storage

**Envelope**
- 18 x 4 mm, 1.8 mm thick with parts

Our last strip's current reading shifted with load and board temperature; the sensing part was fine. Welding also cracked joints beside the tabs.

Resistance added from cell to lead, both poles together, should stay under 100 mΩ. Chips and sense method are open. Fine pitch is acceptable if ordinary assembly manages it.
