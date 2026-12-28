# Radio trigger boxes for a mine field school

Every summer I take physics students into a disused mine to send ultrasonic pulses through rock pillars. The pulser stands on one side and oscilloscopes on the other, and we average hundreds of shots. The trigger cable is always too short, and satellite timing doesn't work down there.

I'd like five identical battery boxes, one set as sender and four as receivers. A button or a 3 to 5 V rising edge on the sender's BNC starts a shot, and then every box, the sender included, puts a pulse on its own output BNC. A slow or variable start is fine. What matters is that the outputs keep a fixed offset from each other, within ±10 ns for 95 % of shots, the same after every restart.

It should work over 30 m of open tunnel at up to 100 shots a second. One miss in a hundred doesn't matter.

A published experiment did this with DW1000 ultra-wideband radios by using the chip's own event signal, since software in the path spoils the timing. I'd follow that, as a module or bare chip.

Outputs must give at least 2.5 V into 50 ohms for about 10 µs, rising in a few nanoseconds. That mustn't disturb the radio.

Each box runs a full eight-hour day on one 18650 cell and charges from USB-C. The cases are small, plastic and usually damp.
