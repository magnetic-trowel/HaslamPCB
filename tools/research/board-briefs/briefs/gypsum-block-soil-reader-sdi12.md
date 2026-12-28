# Eight-sensor soil tension reader for an SDI-12 logger

Hi, here's the orchard board we talked about. We bury Watermark 200SS granular-matrix sensors at several depths, and I want one board on a post that reads eight of them and hands the numbers to whatever logger the grower already owns.

**Soil side**

Each Watermark is just a resistor on a two-wire cable of up to 30 m: about 550 ohm in saturated soil, near 30 kohm when it is very dry. I need 3 % from 500 ohm to 30 kohm. Two buried 10 kohm NTC thermistors, good to 0.5 °C, correct for soil temperature.

DC eats the electrodes. The maker wants equal time in each polarity, no more than 50 ms of excitation in total, and each reading taken within 100 µs of applying the voltage. Long cable has a few nanofarads, so please check that a dry sensor has settled by then.

**Logger side**

Three wires: 12 V, ground and SDI-12 data (version 1.4). The supply is anywhere from 9.6 to 16 V, off a small solar battery. Several of these may share one bus, so an unpowered board mustn't drag the data line down. Asleep but still answering a wake-up, I'd like under 50 µA from the 12 V. While measuring, 30 mA for a couple of seconds is fine.

**What went wrong last time**

All the sensors sit in the same wet ground, and the logger is earthed. Our first try switched only one wire of each sensor, so we were partly measuring the soil between them, and the electrodes were gone in a season. An unread sensor has to be disconnected on both wires, and nothing on the soil side may have a DC path to the logger.

These cables also pick up nearby lightning, so every one needs protection. Mind its leakage in a hot box: a microamp is already an error at 30 kohm.

**Box**

Small polycarbonate enclosure, -20 to 60 °C, damp, all cables entering from below, so terminals along one edge please. Isolation method, switching, processor and supplies are up to you.

Thanks!
