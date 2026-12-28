# Voltage restorer for the fridge end of a long cable

Camping fridges in the back of a wagon cut out while the battery up front is still healthy. The cable loses a volt or more when the compressor runs, and the fridge reads that as a flat battery.

We want a box beside the fridge that takes whatever arrives, 9.5 to 15 V, and gives a steady 13.0 V. The fridge averages about 3 A but takes 6 A while the compressor starts, without a dip it would notice.

A steady output pulls harder as its input falls: nearly 9 A at 9.5 V, through as much as a quarter of an ohm of cable, there and back. On a worse cable, let the output sag gently, never chatter on and off.

We are also hiding the battery from the fridge's own cutout, so your board takes over. It stops when the battery itself, not the voltage at our end, has been under 11.8 V for a minute, and restarts above 12.5 V. Within 0.2 V will do. Batteries are lead-acid, and there is no sense wire.

The box is sealed, has no fan, and can sit in a 50 °C car. Aim for 94 % efficiency at full load and under 5 mA with the fridge switched off. Expect reversed plugs and alternator spikes. Screw terminals, and one light that tells a bad cable from a flat battery.
