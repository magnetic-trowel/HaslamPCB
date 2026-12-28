# CubeSat power card that stays off until the battery has recovered

The failure report we keep rereading is about another student satellite. Its battery ran down, the supply cut out, the unloaded battery bounced back, and it rebooted up to 150 times per orbit. For our own 1U we want a power card that can't do that, with no software in the decision.

**Sources.** Three solar inputs, one per axis, with opposite faces sharing. Each face is two triple-junction cells in series: 4.8 V and 0.5 A at best, but up to 6.5 V open-circuit when it comes out of eclipse very cold. The satellite tumbles, so an input goes from dark to full sun in seconds. Each needs its own peak-power tracking. The battery is a 2S lithium-ion pack, 2.6 Ah, 6.0 to 8.4 V, with its own protection and a thermistor.

**Loads.** Two switched 3.3 V outputs (2 A total) and two switched 5 V outputs (1.5 A total), each with its own current limit. That is a 14 W peak for short radio passes, yet we collect only about 2 W averaged over an orbit.

**The lockout.** Shed everything at about 6.4 V, then stay off until the pack has truly recovered, about 7.4 V. A cold pack can rise more than half a volt just from losing its load, and charging lifts it further, so neither may fool the circuit. Several dark orbits are fine. While locked out, the card may take no more than 100 µA from the pack. If the pack is so empty that its protection has opened, sunlight alone must restart charging. Never charge below 0 °C, also without software.

The flight computer switches loads and reads telemetry over I2C: voltage and current for every panel input, the pack and each output. The other team had no panel readings and never learned why they were losing. After a recovery, the computer's own 3.3 V output comes on by itself.

Two deployment switches and a remove-before-flight pin must each keep the satellite dead, panels included.

It's a standard 90 x 96 mm stack card with the 104-pin connector, pinout yours. In vacuum its heat leaves only through the four corner standoffs, at -20 to +60 °C. No wet electrolytics.
