# Stand-alone anchor watch with a siren, two weeks per charge

Phone apps make poor anchor alarms. On our sailing club's boats, which cruise for a week or two at a time, the phone goes flat, or its operating system quietly stops the app, and nobody finds out until the boat is on the rocks. We want a palm-size box that sits beside the bunk, watches the boat's position by satellite, shows the drift at a glance and wakes everyone if the anchor drags. We'd build 50.

**What it does**

- The crew drops anchor, turns a knob to set the radius (10 to 150 m) and presses it. From then on the box looks after itself.
- It checks position at least every 30 seconds. One bad fix must not wake anybody; our firmware adds up how far and how long the boat has been outside the circle.
- It alarms for dragging, for loss of satellites lasting more than a few minutes, and for a low battery.
- During an alarm it keeps tracking and updating the display. The skipper needs to see which way the boat is going while the siren is sounding.
- Phone connection over Bluetooth Low Energy is a convenience for settings and a drift plot. The alarm must never depend on it.

**Power**

- One protected 21700 lithium-ion cell, 5000 mAh, in a holder so it can be swapped.
- 14 days of continuous watch at one position check every 30 seconds, with enough left at the end for the alarm below. That is about 12 mA average for everything. A hobby build we tried took 40 to 50 mA.
- USB-C for charging at 5 V, about 1 A. Plugging or unplugging in the middle of a watch must not restart it or lose the anchor position. Cheap 12 V chargers on boats are electrically filthy.
- When switched off it should keep most of its charge over a winter in a locker.

**Siren**

- At least 100 dB at 1 m, pulsed, around 3 kHz, from a sounder mounted in the box.
- It has to sound for 30 minutes starting from 10 % charge, in a cabin at 5 °C, no more than 3 dB quieter than from a full cell.
- We estimate about 3 W into the sounder drive during each pulse, with pulses about half the time. From a cold, nearly empty cell that is over an amp in bursts. On our prototype the first burst pulled the supply down, the receiver restarted, and the box announced that it had lost its position.
- If the processor hangs, the siren should go off by itself. Silence must never be the failure mode.
- A short, quieter self-test at the start of each watch, able to tell whether the sounder is really connected.

**Satellite receiver**

- u-blox MAX-M10S or something similar, on the lowest-power settings that still hold a sensible position at anchor.
- Internal antenna, looking up through a plastic lid and usually a fibreglass deck. That is a weak signal to start with.
- A socket for an external active antenna, for our two steel boats. The box should use it when it's plugged in, and survive a shorted antenna cable.

**Display and controls**

- 1.54 inch, 200 x 200 e-paper module on its usual 24-way flat cable. It makes its own drive voltages of around 20 V with a small switching circuit on our board.
- Rotary knob with push, plus one large separate button to silence the alarm. Both are used in the dark by someone half asleep.
- Some light on the display when the knob is touched.

**Box**

- Hand-held plastic case, roughly 110 x 75 x 32 mm outside, with cell and board inside. Display and knob on the top face, USB and antenna socket on one short end, sounder facing out of the other.
- Damp and salty air, 0 to 45 °C, the odd splash. It will be dropped.

**What worries us**

The position check, the display's switching supply and the siren's drive all live within a few centimetres of an antenna listening to signals far below the noise. If the receiver goes deaf whenever the siren sounds or the display refreshes, the box fails at the one moment it's needed. We'd like to be able to compare satellite signal strengths with each of them on and off.

**Yours to decide**

Processor (something with Bluetooth and good sleep), siren drive, antenna type, how the hang detection works, and whether the receiver runs all the time or in short sessions. We write the firmware. Connecting to the boat's instruments and warning people ashore are out of scope.
