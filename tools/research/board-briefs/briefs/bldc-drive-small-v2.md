# Round 24 V brushless belt drive with encoder and CAN

I look after a parcel sorting line made of short belt sections. Each section has its own brushless motor, and I want one drive board per motor to replace a mix of bought-in drives that nobody can get spares for. A line has six drives. A central controller sends each one a speed and a torque limit, and the drive has to hold them smoothly and report faults.

The motor is a three-phase permanent magnet type wound for 24 V, four pole pairs, 3000 rpm at full speed, about 0.3 mH between leads. It takes 5 A RMS per phase continuously and 10 A RMS for up to 2 s when a loaded belt starts. I want sinusoidal field-oriented control, inaudible switching, and torque good to about 5 % from a tenth of rated current upwards.

The motor has an incremental encoder: 1000 lines, A, B and index as RS-422 differential pairs, fed with 5 V at up to 100 mA from the drive. The belt must hold any speed from 60 to 3000 rpm within 1 % and start under load without jerking backwards.

Motor and encoder leads come out of the motor together, 80 mm long. On one of the old drives the encoder gained counts whenever the motor was working hard, because the phase wires switch the full supply voltage right beside it.

Supply is 24 V DC, plus or minus 10 %, over a 2 m cable from a shared power supply. A slowing belt pushes energy back. The supply has a brake chopper, so the drive doesn't need one, but the bus can sit at 30 V for a second while it works. People do plug a drive in with the supply already on, and once in a while the wrong way round; neither should destroy it. A shorted motor lead should trip it, not burn it.

Commands arrive over CAN at 1 Mbit/s, one command and one status frame per drive every 4 ms, on a daisy chain about 10 m long in total. Give it two 4-way JST GH connectors in parallel, with 5 V, CAN high, CAN low and ground in that order. The 5 V pin only passes from one connector to the other. Node number and bus termination must be settable without a laptop. A loose supply negative once sent the motor's return current down the thin CAN ground wire and cooked the harness. That must not be possible here.

A 24 V enable line from the safety relay has to stop the motor without any help from the firmware.

My firmware runs on the STM32G4 family, so stay with that and bring out its debug port.

The board goes behind the motor, under its rear cover, no fan, in a dusty hall that reaches 40 °C. It has to be round, 40 mm in diameter at most, and 15 mm tall including parts on both sides. The motor's aluminium end cap is flat, has no shaft coming through, and can be tapped for screws anywhere. It can take heat from the board, but runs at 70 °C itself. Supply, CAN and enable come in through a slot on one side of the cover; motor and encoder leads arrive on the other. Those leads may be soldered on; all other cables must unplug.

Power stage, current sensing, protection and layer count are up to you. I'd build about fifty.
