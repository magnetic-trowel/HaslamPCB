# Two-motor driver that rides on a 20 g gimbal

I built a little pan/tilt gimbal that steadies a 20 g low-power laser or camera. My old board's driver chips are discontinued, and every FOC board I can buy is meant for motors fifty times bigger.

It bolts to the moving platform, so the motors have to carry it: 3 g at most, no bigger than 20 x 25 mm.

It drives two three-phase gimbal motors wound for 5 V. Tracking takes 30 to 80 mA per phase, peaks 400 mA. I want real current control on both axes; voltage-only drive cogs visibly at slow speed. At 30 mA, sensing error can swamp the reading.

Each motor has a magnetic angle sensor (14-bit, SPI, 3.3 V) on up to 100 mm of thin flexible cable that runs alongside the phase wires. A six-axis IMU on this board measures the platform itself, and it dislikes heat. Target: beam steady to 0.05 degrees over a few seconds while I walk; slow drift is fine.

Power is a 2S or 3S lithium pack, plugged in live. The payload needs 5 V at 150 mA, switched. Commands arrive over a 3.3 V UART at 1 Mbaud, down the same thin loom as the battery.

I'll write the firmware for an ARM microcontroller and need debug pads. Use plentiful parts and spacing an ordinary assembler can build; my last tiny board came back shorted.
