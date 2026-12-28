# Inline regen clamp for 24 to 48 V servo drives

Our customers run two to four servo drives from an ordinary switching supply. When an axis brakes, the energy comes back up the bus and the supply trips, or a drive dies. This unit goes between supply and drives. Forward current passes with almost no loss. Returned current is kept out of the supply and burned in an external resistor.

It has to work without firmware: analog or fixed logic, no processor, nothing to update.

| | |
|---|---|
| Supply | 24 or 48 V nominal, 20 to 52 V actual |
| Forward current | 40 A continuous in 40 °C still air, 80 A for 3 s |
| Loss, positive path | under 50 mV at 40 A |
| Returned current | 60 A for 3 s, 10 A average |
| Output rise | never more than 4 V above the supply; drives are damaged at 60 V |

The customer supplies the wire-wound resistor, on up to 1 m of cable, at least 0.35 Ω on 24 V and 0.7 Ω on 48 V. It has up to 10 µH and gets switched at up to 90 A. The drives add between 1000 and 5000 µF, and at the small end 60 A uses up the 4 V in under 70 µs. The clamp must not chatter when an axis is holding position or the supply ripples.

A PT1000 watches the resistor. If braking simply stops when it overheats, the bus runs away, so we want two steps. At 150 °C an isolated contact opens and drops the drives' enable line (24 V, 100 mA). At 180 °C braking stops regardless. A broken or shorted sensor counts as hot, but must also drop the enable before braking stops. If the braking transistor fails short, the supply feeds the resistor indefinitely, so propose something for that case.

About 100 x 80 mm, bolted flat to a machine plate, which may be the heatsink. Supply terminals on one short end, drives and resistor on the other, all for 10 mm² wire. Three LEDs: powered, braking, too hot.

Transistors, sensing, bus capacitance and copper weight are your choice. The supply soft-starts; no precharge needed.
