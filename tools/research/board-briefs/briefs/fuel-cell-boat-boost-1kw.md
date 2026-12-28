# 1 kW fuel-cell boost for a student boat

The small hydrogen boat my students race needs a board that feeds its battery bus from the fuel-cell stack without hurting the stack.

The stack gives up to 48 V with no load, about 45 V at idle and 27 V at full power, at 37 A. The bus is a lithium battery, 50 to 58 V.

We control stack current, not output voltage; the setpoint comes over CAN at 500 kbit/s. The blower needs time to bring air, so current may rise no faster than 5 A per second, but must be able to drop to zero at once. No CAN message for half a second, stack below 25 V, or the kill-switch loop (a normally closed contact) open: stop, with the last two working even if the firmware has hung.

Ripple ages the membrane. I want under 1 A peak to peak at the stack terminals across the whole voltage range.

Nothing may push current back into the stack, even when a transistor fails short, and the battery can feed that fault with hundreds of amps. The battery's own contactor can also open while we are at full power.

Aim for 95 % at full load. The board can bolt to an aluminium plate that reaches 45 °C. Expect vibration and spray outside the box. Students will wire it, so make the terminals hard to get wrong.
