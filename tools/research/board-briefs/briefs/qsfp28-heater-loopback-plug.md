# Loopback plug with adjustable heat for QSFP28 ports

| Interface | What it has to do |
|---|---|
| Host card edge | Standard 38-contact QSFP28 module edge, hot-pluggable, gold fingers |
| High-speed lanes | Four lanes at 25.78 Gb/s, each host transmit pair returned to the matching receive pair, 100 ohm differential, AC-coupled inside the module as the standard expects |
| Management bus | Two-wire target at up to 400 kHz with an SFF-8636 memory map |
| Control lines | Module select, reset, low-power mode, present and interrupt, all behaving as in a real module |
| Power | 3.3 V ±5 % from the host on three supply contacts, each rated 1 A continuous |

We build and commission network switches. Before one ships we fill every port with dummy modules for two days: traffic loops back through each port while the plugs make as much heat as real optics would. The plugs we rent draw one fixed power, so we can't exercise the fan control.

The heat is set over the management bus from about 0.5 W to 5 W in steps of 0.25 W or finer, counting everything the plug draws. It should hold the setting within 0.2 W wherever the host's supply sits in its range. At the top setting we advertise the 5 W power class, so 5 W is a ceiling at high supply too. That is up to 1.6 A at low supply, a little over the standard's current figure, which our cages allow.

A plug must never surprise a host. It wakes in low-power mode, under 1.5 W, and stays there until the host allows more; above 3.5 W needs the separate high-power enable in the memory map. Hot-plug inrush has to stay under 600 mA peak. Hosts also dislike noise pushed back at them: the limit is 15 mV rms from 10 Hz to 10 MHz.

It must report its own temperature and supply voltage through the normal monitoring registers, since the switch steers its fans by them. I need the reading to follow the case temperature near the spot where an optical module runs hottest, within 3 °C. The case may reach 70 °C in use. If the airflow fails, the plug should cut its heaters by itself and raise the interrupt. Traffic must keep looping when that happens, and also with the controller held in reset.

For the lanes, less loss is better. I would like no more than 3.5 dB at 13 GHz from finger to finger, coupling capacitors included, and no lane noticeably worse than the others. The heaters share a board barely wider than the connector with those pairs, so heat, supply current and 25 Gb/s all want the same few millimetres.

The board goes into a bought die-cast QSFP28 shell with a pull tab. Take the card-edge outline, finger lengths, thickness and bevel from the published module drawing. Behind the edge, assume about 16 mm of width and 55 mm of length until I send the shell drawing. The shell carries the heat out to the cage and its airflow, so tell me which faces need a thermal pad. Parts on both sides are fine.

Choice of controller, heater arrangement, power measurement and board material is yours; tell me if ordinary low-loss laminate won't meet the loss figure. I also need a way to load firmware and a serial number with the shell off. No retiming or error counting.
