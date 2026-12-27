# ESP32 carrier that shrugs off jammed servos

My students' robots run from an ESP32 DevKit on a breadboard, and whenever a gripper jams the ESP32 restarts. I'd like a carrier board instead.

- **Host:** genuine ESP32-DevKitC V4, 38 pins, rows 25.4 mm apart, in sockets. USB connector and both buttons stay reachable.
- **Battery:** 7 to 15 V measured at the board, two or three lithium cells or a 12 V lead-acid. It will get connected backwards.
- **Servos:** six standard three-pin headers for MG996R-size servos, about 1.4 A each when stalled. Rail 6 V, 6 A continuous.
- **All six jammed:** 8.4 A. The servo rail may limit or sag, but the ESP32 must not notice and nothing may burn.
- **ESP32 feed:** 5 V, 600 mA to allow for Wi-Fi peaks.
- **Servo signals:** some of my servos ignore 3.3 V pulses, so give them 5 V ones. No twitch while the ESP32 boots or is being flashed.
- **Spare pins:** usable leftover GPIOs on a labelled header with 3.3 V and ground.

The awkward part is USB. Espressif says to power the DevKit from one source only, yet students will plug in a laptop with the battery on, off, or going flat. Neither source may push current into the other, and the servos must never run from the laptop.

It sits in an open chassis with no fan. Two layers and mounting holes, please.
