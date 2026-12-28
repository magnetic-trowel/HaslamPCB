# Two-axis force-feedback flight stick driver

One board to replace the pile of hobby motor drivers under my home-built flight stick. It runs the pitch and roll motors and appears to the PC as a USB force-feedback joystick.

**Motors and sensing**
- Two three-phase brushless motors, each 8 A peak and 4 A continuous per phase, near standstill most of the time
- Field-oriented control with about 20 mA current resolution; coarser feels gritty
- One absolute magnetic encoder per axis, 3.3 V SPI, on 0.5 m of cable beside the motor leads

**Power**
- 24, 36 or 48 V bench-type supply, up to 350 W, which cannot absorb returned current
- Connector for an off-board brake resistor; tell me what value and rating to buy

**Control**
- STM32G4, since my firmware is written for it; full-speed USB
- Header for the grip: 3.3 V, SPI, eight spare inputs
- Dry-contact torque-enable loop through a hand sensor and e-stop. Opening it must remove torque without firmware

**The catch**
The player's arm back-drives these motors constantly. A hard slam returns about 150 W for 0.3 s, and my last driver died from the bus rising. The bus must stay safe at any of the three supply voltages, with firmware crashed, torque disabled or the supply unplugged. That driver's MOSFETs also switched themselves on briefly at 48 V.

It sits in a closed wooden base, no fan, at 35 °C ambient.
