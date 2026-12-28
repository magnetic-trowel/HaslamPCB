# Winter keeper for a generator's lithium starter battery

**Problem.** Standby generator, unheated garage, down to -30 °C. Starter battery is a 4-cell LiFePO4 pack, 12.8 V, 5 Ah. The manual says no charging below 0 °C or above 45 °C, never above 15.0 V or 1.6 A, and no cranking below -10 °C. The generator charges the pack as soon as it runs, whatever the temperature.

**Wanted.** One board, mounted beside the battery, that keeps the pack warm and full on mains power and stops any source from charging it cold.

**Connections**

- Wall adapter, 12 V nominal, 3 A, 2 m lead.
- Generator charging lead, now on battery positive; will be rerouted through this board. 13.8-14.8 V running, good for about 2 A. Measured 35 V peaks with the lead open at speed.
- Battery, on its own fused lead. The starter cable stays bolted to the battery and bypasses this board. Cranking pulls the pack to 7 V.
- Heater pad, 12 V, 15 W.
- Temperature sensors, one on the cells, one on the pad.

**Behaviour**

- Hold the cells between 5 and 10 °C whenever mains is present.
- No charge outside 0-45 °C. Allowed current rises gradually with temperature, full rate only above 10 °C. Applies to both sources. Once full, hold at about 13.6 V.
- Pad and charger together can ask for more than the adapter has. Heat comes first.
- Mains out, generator running: use the generator's output to warm the pack, then charge.
- Both sources dead: pad off. Total battery drain under 100 uA.
- Broken or shorted sensor: no charge, no heat.

**Watch for**

- Cutting off the generator's charger while it is delivering current. The board must survive that and then sit indefinitely with the open-lead voltage on its input.
- The pack has its own protection circuit, which may disconnect without warning, including mid-charge.
- A pad stuck on, against a lithium pack. It needs a second cutoff that does not depend on the main control or its firmware.
- Swapped battery leads.

**Environment.** -30 to +60 °C, condensation, engine vibration while running.

**Indication.** Three states readable from the garage door: ready to crank, warming, fault.

Controller or no controller, and the charger arrangement, are open.
