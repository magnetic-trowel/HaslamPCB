# Crystal-sync motor drive for a 16 mm camera

My 16 mm camera has its original wild motor, which wanders enough that dialogue slides out of sync within a minute. I'm machining a new motor base and need the board that goes in it.

**Motor**

Brushed DC, nominally 12 V. At 24 fps it takes about 9 V and 1.7 A, 4 A to start, one direction only. It drives the camera shaft directly, one turn per frame, so 24 fps is 1440 rpm. A 500-line encoder with an index pulse sits on the same shaft (5 V, quadrature).

**Speed**

One switch runs and stops it; another selects 23.976 (exactly 24000/1001), 24 or 25 fps, held to 10 ppm from 0 to 40 °C. The film claw yanks the load once every turn, so average speed isn't enough: I want the shaft kept within a twentieth of a turn of where the crystal says it should be, with no frames gained or lost over a ten-minute take. A red lamp in the base lights whenever it isn't locked.

On stop, park at the index position so the mirror leaves the viewfinder clear. If the film jams, cut the drive before the gears suffer, within about two frames.

**For the sound recordist**

- Pilot tone: a clean sine, about 1 V RMS, for an old Nagra. 60 Hz at 24 fps or 50 Hz at 25, following the real shaft rather than the crystal. It runs down 10 m of cable to a recorder with its own supply, so please avoid a hum loop.
- Clapper: once locked, flash the 6 V, 150 mA lamp inside the camera for a few frames and send 8 V, a few milliamps, to the recorder at the same moment.

The microphone may be a metre away and a radio mic receiver is often strapped to the camera. The motor drive can't whistle, and brush and switching noise can't get into the pilot line or upset the encoder count.

**Power and space**

Battery on a 4-pin XLR, 11 to 17 V, 3 m lead, occasionally wired backwards. The pocket is 90 x 50 mm with 15 mm clear height, with the motor against one long side.

Control method and parts are up to you.
