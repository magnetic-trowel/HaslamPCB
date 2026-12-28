# Solar surplus sharer for a battery-free vaccine fridge

**Need.** Clinic has a direct-drive vaccine fridge: panels feed the compressor, cold is stored in ice, no battery. Most of the array's afternoon output goes unused while staff pay to charge phones elsewhere. Board goes between array and fridge and sends spare power to a separate 24 V battery. Lights and phone sockets already hang off that battery through their own fuse box.

**Rule 1.** Fridge wins, always. The compressor must start whenever it wants to, exactly as if the board were not there.

**Array.** Up to 400 W, up to 45 V open circuit at 25 °C, about 50 V on a cold bright morning. Operating voltage 26 to 38 V depending on module type and heat. Short-circuit current up to 14 A. Roof cable about 15 m, lightning country.

**Fridge.** Variable-speed DC compressor with its own controller, 10 to 45 V class but already proven on this array, 60 to 120 W running. Assume 10 A for about 0.3 s at start. No signal available from it. It cannot be modified and it retries only after a wait, so a failed start costs cooling time. In normal operation the board may cost the fridge no more than 0.3 V.

**Battery.** 24 V nominal, 22 to 29.2 V, lead-acid or LiFePO4, selected at installation. Charge up to 10 A. Panel voltage can be above or below battery voltage. The battery must never power the fridge, and the board may take no more than 1 mA from it overnight.

**What makes it hard**

- A panel shows only what is being drawn, not what it could give. Spare power has to be found by loading the array, and loading it past its peak collapses the voltage the compressor is running on. Clouds move the peak in seconds.
- When the compressor starts, the charger must be off the array within 1 ms of the voltage starting to sag. That is too important to wait for a busy processor. After shedding, come back gently and don't hunt.
- A panel is a current-limited source. If the charger's input fails short, 14 A at most flows, and a fuse sized for normal charging may sit there for hours while the fridge gets nothing. No single failed part on this board, and no firmware state, may cut or starve the fridge. A dead board has to mean a directly connected fridge.

**Controls and indication.** Any small microcontroller. Three lights a nurse can read: fridge has power, sharing, fault. Measure fridge current and battery charge, keep daily watt-hours for a year, read out over a simple serial or USB port. No radio.

**Environment.** Wall box beside the fridge, sealed against dust and insects, no fan, 0 to 50 °C ambient. Expect 95 % efficiency or better at 250 W; the remaining heat stays in the box. Array and fridge terminals together on one side, battery terminals on the other. Terminals take 6 mm² wire. A technician with a screwdriver and a multimeter fits it and must be able to bypass it by moving two wires.

**Open.** Converter topology, how surplus is estimated, how a failed charger is disconnected, surge protection scheme. State what happens for each single failure in the path between array and fridge.

**Not included.** Battery protection, load outputs, fridge temperature monitoring.
