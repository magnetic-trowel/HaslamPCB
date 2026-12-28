# Coop door controller, light-operated, no firmware

**Function.** Open a chicken coop's sliding door in the morning, shut it at dusk. No microcontroller, clock or radio.

**Power.** 12 V 7 Ah sealed lead-acid, 10.5-14.8 V, sometimes on a charger. Must last a winter uncharged; standby under 100 uA.

**Motor.** 12 V brushed gearmotor on 3 m of wire. 0.3 A running, 1.5 A stalled, 10-20 s travel. Limit switch at each end.

**Light.** Sensor on a 1 m lead. Close below about 15 lux, open above about 40 lux, each only after roughly 10 minutes of steady light or dark. Both levels trimmable. Clouds and headlights must not move the door. Neither may the yard lamp, which puts up to 5 lux on the sensor.

**Obstruction.** Closing force adjustable, low enough not to hurt a hen. If blocked: reopen, wait about a minute, try again, until shut. Motor start surge must not count as a hen. Opening may use much more: grease stiffens and the door ices up.

**Manual.** Open / Auto / Close switch. Limits and force protection stay active in all positions.

**Power return.** From any door position, go to the right state without help.

**Environment.** Vented box in the coop: -20 to 40 °C, condensation, ammonia, dust. Watch the timing and light-sensing nodes. They run on tiny currents that a damp film will shift. Field wiring on screw terminals.

**Out of scope.** Door mechanics, predator latch, charger.
