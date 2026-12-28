# Garage door board for an ESP32 DevKit

Customers whose garage doors I fit keep asking for phone control. The answer is a carrier board that an ESP32-DevKitC V4 plugs into, mounted beside the opener in a double garage.

**Power** comes from the opener's accessory terminals. Depending on the make that is 12 to 24 V, AC or DC, either way round. The 24 V AC ones peak near 34 V on paper and over 40 V when lightly loaded, and they dip when the motor starts. Those terminals also feed the safety beams, so average draw should stay under 2 W except during a closing warning.

**Outputs.** Two dry contacts, one per door, wired across the existing wall buttons, which carry 24 V at a few milliamps. A press is about half a second. The two openers may be different makes, so the contacts can't share anything with each other or with our supply.

**Inputs.** Two magnetic door switches, one per door, each on up to 10 m of bell wire stapled alongside the motor cables. Expect shorts, cuts and spikes from nearby storms.

**The one that matters:** the door must never move by itself. ESP32 pins jump about while the chip boots, and some of them decide how it boots, so whatever hangs on them can stop it starting. A stray half-second pulse opens somebody's house at three in the morning. No power cut, brownout, reset, crash, firmware update or missing DevKit may close a contact. If the software locks up in mid-press, the contact has to open within 2 seconds on its own.

US rules want a warning before a door closes with nobody watching: a beeper you can hear across a garage and a flashing light of at least 360 lumens, both on the board.

I set these up from a laptop over the DevKit's USB socket. Espressif says to power that board from one source only, and somebody will leave the opener supply connected, so make that harmless.

Screw terminals for 0.5 to 1.5 mm² wire, labelled. Garages run from -20 to 45 °C and get damp. The WiFi end of the DevKit needs to sit clear of metal and wiring. Openers that only accept coded wall consoles are not our problem.
