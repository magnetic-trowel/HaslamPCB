# Sensorless 24 V brushless belt drive with CAN

I look after a parcel sorting line made of short belt sections. Each section has its own brushless motor, and I want one drive board per motor to replace a mix of bought-in drives that nobody can get spares for. A line has six drives. A central controller sends each one a speed and a torque limit, and the drive has to hold them smoothly and report faults.

The motor is a three-phase permanent magnet type wound for 24 V, four pole pairs, 3000 rpm at full speed, about 0.3 mH between leads. It takes 5 A RMS per phase continuously and 10 A RMS for up to 2 s when a loaded belt starts. I want sinusoidal field-oriented control, inaudible switching, and torque good to about 5 % from a tenth of rated current upwards.

The motor has no encoder or Hall sensors, only its three phase wires, so the drive has to work out the rotor angle electrically. The belt must hold any speed from 300 to 3000 rpm within 1 %. A small jerk at the start is acceptable, but the drive must be able to pick up a belt that is already coasting without stopping it first.

The motor cable is 3 m long. On one of the old drives the angle estimate fell apart at low speed, because at 300 rpm the motor only generates about 1 V per phase, on wires that switch the full supply voltage.

Supply is 24 V DC, plus or minus 10 %, over a 2 m cable from a shared power supply. A slowing belt pushes energy back. The supply has a brake chopper, so the drive doesn't need one, but the bus can sit at 30 V for a second while it works. People do plug a drive in with the supply already on, and once in a while the wrong way round; neither should destroy it. A shorted motor lead should trip it, not burn it.

Commands arrive over CAN at 1 Mbit/s, one command and one status frame per drive every 4 ms, on a daisy chain about 10 m long in total. Give it two 4-way JST GH connectors in parallel, with 5 V, CAN high, CAN low and ground in that order. The 5 V pin only passes from one connector to the other. Node number and bus termination must be settable without a laptop. A loose supply negative once sent the motor's return current down the thin CAN ground wire and cooked the harness. That must not be possible here.

A 24 V enable line from the safety relay has to stop the motor without any help from the firmware.

My firmware runs on the STM32G4 family, so stay with that and bring out its debug port.

The board goes in an aluminium side channel, no fan, in a dusty hall that reaches 40 °C. It can be up to 100 x 60 mm and 30 mm tall, and it can use the channel as a heatsink. Supply, CAN and enable come in at one short end; the motor leaves at the other. All cables must unplug.

Power stage, current sensing, protection and layer count are up to you. I'd build about fifty.
