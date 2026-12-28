# One spine board with twelve motor drives for a robot dog

Every year the student teams on our university robotics course build 9 kg robot dogs with twelve bought motor drives stacked in the body. Crimps shake loose, one drive dies and takes its neighbours down. I want one board down the spine and no wiring between drives.

**Drives.** Twelve field-oriented drives for brushless motors, each good for 10 A peak phase current for a second and 4 A continuous. Four legs, three motors each. The joints have no absolute sensors. At power-up each motor creeps to its end stop and we watch for the current to rise, so I need to see a 0.3 A change at near-zero speed while the other eleven are switching.

**Encoders.** Each motor carries an AS5047P board we already own, read over SPI at 3.3 V, on up to 400 mm of cable tied to the motor leads.

**Power.** 6S lithium pack, 18 to 25.2 V. Expect 15 A continuous and 40 A for half a second in a jump. A landing sends up to 40 J back in a tenth or two of a second. If the pack connector bounces open just then, the drives must survive. The board also feeds a Raspberry Pi 5 with 5 V at 5 A, without dipping.

**Control.** The Pi sends commands to all twelve joints and reads them back 1000 times a second, plus an IMU on the board. The link type is your choice. If it goes quiet for 20 ms, the legs go limp gently, not suddenly. A wired stop button must remove all motor torque without any software.

**When things break.** A shorted motor lead or dead drive must cost us that joint only. I want a light beside each motor connector showing which one failed. Motor and encoder plugs need to latch and be impossible to swap.

**Fit.** 280 x 80 mm at most, between the side rails, with each leg's connectors at its own corner. There is no fan. The underside can sit against the aluminium belly plate, and air inside reaches 45 °C.

Repairs are done here with hot air, so think about what a student can replace. Processor count, power stages and layers are yours.
