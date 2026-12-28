# Flash stimulator and retinal response recorder for a teaching lab

Vision-science students will use this board to record their own electroretinogram: a dome in front of the face flashes, and adhesive skin electrodes under the eyes pick up the retina's reply. It is for teaching and research, not diagnosis.

**Interfaces**

| Side | Connection |
|---|---|
| Person | Five electrode leads, 1 m, standard 1.5 mm touch-proof sockets: active and reference for each eye, plus one common |
| Dome | White flash LED string, about 12 V at 1 A; white background LEDs, about 9 V at up to 50 mA; a photodiode watching the dome wall. All on one 0.5 m cable |
| Computer | USB-C, data and all power, 5 V at no more than 500 mA. The laptop may be on its mains charger |

**Limits that are not negotiable**

- The person is isolated from the USB side and from the LED drive to medical-grade levels: designed for 4 kV withstand, with leakage well below 100 µA at mains voltage.
- With any single component failed, no electrode can carry more than 50 µA DC.
- Whatever the firmware does, no flash can outlast 6 ms, and the flash LEDs can never average more than 10 % of full output. A crash with the LED on must end in darkness by itself.

**Stimulus**

Flashes of 1 to 5 ms, repeatable to 1 %, with strength adjustable over at least 1000:1. Students will mostly run two flashes a second over a steady background and average 50 of them. A 30 Hz flicker mode uses about a third of full flash strength. Dark-adapted sessions use single flashes 10 s or more apart. The background must not flicker. The photodiode reading should confirm every flash.

**Recording**

The response at the skin is typically 10 to 20 µV, begins within a few milliseconds of the flash, and sits on electrode offsets that can reach 300 mV. We need 0.3 to 300 Hz, at least 2000 samples per second on both eyes simultaneously, and input noise no worse than about 1 µV RMS before averaging. Electrodes should be under 5 kohm, but students prepare skin badly, so expect 20 kohm and mismatched pairs, and tell us when one has come loose. Each record carries 20 ms before the flash and 300 ms after it, with the flash placed to within 0.1 ms.

**The real difficulty**

An amp switches on at the very instant we start listening for microvolts, and because it is locked to the flash, averaging makes any leakage clearer instead of removing it. A coupled pulse looks just like an early retinal wave. The acceptance test is a resistor network in place of the person, dome covered, full-strength flashes, 200 averages: the trace must stay under 0.5 µV throughout, including during the pulse. The LED cable, the isolated supply and the recharging of whatever stores the flash energy are all suspects.

**Practicalities**

The board goes in a plastic desktop case, with electrode sockets on one side and the dome and USB connectors on the opposite side. The room is dark: every indicator must be able to go fully off, and nothing may glow through the case during a dark-adapted run.

The biopotential converter, the isolation arrangement and the microcontroller are your choice; an ADS1299-class part would suit us but is not required. The dome, LEDs, electrodes and PC software exist or will be ours.
