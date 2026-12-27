# Motor drive for an ultra-efficient one-person race car

A streamlined battery car built for mileage competitions needs only about 20 W of average motor power at 25 km/h. Ours is driven as pulse and glide: 100 W for 8 seconds, then 32 seconds of coasting. Its off-the-shelf bicycle controller wastes more in its own electronics than the tyres do.

**Vehicle side**
- 13-cell lithium pack, 39 to 54.6 V, through a fuse and an external emergency-stop contactor. The contactor closes straight onto the board, so no bang at switch-on.
- Direct-drive three-phase hub motor, trapezoidal, about 30 V line-to-line back-EMF at our 35 km/h top speed, 0.4 mH line to line. No freewheel: it keeps turning while we coast.
- Three 5 V hall sensors on 1 m of cable beside the phase wires.
- Driver's pulse button, a dead-man switch that removes drive in hardware, and CAN at 500 kbit/s to the dashboard, which may go quiet while coasting.

**Performance**
- 99 % efficient or better from 50 to 150 W, counting everything the board consumes. At 50 W that is half a watt for all of it.
- Below 20 mW from the pack while coasting, halls included.
- From coast to smooth torque on a spinning wheel in 100 ms, without a jerk.
- 300 W for 10 seconds on hills at 25 km/h, with phase current limited to 15 A even if the wheel is stalled. No heatsink and no fan.
- No regenerative braking; the board must not brake the wheel while coasting.

**Metering**
- Pack voltage, current and accumulated energy, within 0.3 % from 10 to 300 W. One calibration per board is fine.
- Easy connection for an external power analyser at input and motor.

**Constraints**
- STM32G4 microcontroller; our commutation and dead-time tuning code already runs on it.
- At most 100 x 70 mm, in a ventilated plastic box behind the seat, 0 to 45 °C.

Do not simply slow the PWM: that moves the loss into the motor, where our battery still pays for it. Switching frequency, transistors and housekeeping supply are yours; please send the loss budget behind them.
