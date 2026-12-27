# Bus-powered wall controller for heat pumps with a two-wire thermostat line

**Purpose.** A replacement room controller for split and air-to-water heat pumps whose thermostat connects by a two-wire home-bus (HBS) line. It shows room temperature, set point and operating state on an e-paper display, lets the occupant change them, and passes the same data to the home network over Wi-Fi without a cloud account. It must work alone on the line or in parallel with the original thermostat. The pair is also the only power at the wall.

**The line.** Two unshielded conductors, up to 50 m, often laid beside the outdoor unit's mains cable. Installers connect them either way round. The pair carries 13 to 17 V DC with 9600 baud data superimposed as alternating pulses of a few volts, each half a bit long, with no DC content. We receive and transmit: when the heat pump's controller addresses us, our answer is due about 25 ms later.

**Power budget.** We allow 25 mA average from the line, roughly 0.37 W, or about 0.3 W after losses. The Wi-Fi module peaks near 350 mA at 3.3 V during transmission, and joining a network can average over 100 mA for several seconds. None of this may appear on the line. Seen from the bus, the unit should draw a current that changes only slowly, and should present at least 1 kΩ to the signal across its main band, about 2 to 20 kHz.

This is where our prototype failed. Its switching regulator sat directly behind the bridge, its input capacitors swallowed the data, and every Wi-Fi burst put a dip on the line. The heat pump logged a communication fault and stopped heating. If stored energy runs low, the radio has to wait and the bus must carry on. The same applies at power-up, when empty storage must not pull the line down.

**Electronics we have settled.** Firmware exists for the ESP32-C3, so please use one of its modules with integrated antenna. The display is a 2.9 inch black-and-white SPI e-paper panel on a 24-way, 0.5 mm flex. Four push buttons sit below it. The bus transceiver is open, but single-chip types with built-in power extraction have been hard to buy.

**Room sensing.** Temperature to ±0.3 °C and humidity to ±3 %, measured in a closed plastic housing that also contains a third of a watt of electronics. Self-heating will spoil this if ignored.

**Other connections**
- Two-pole screw or spring terminal for the line, accepting 0.75 to 1.5 mm² wire, reached from the back.
- Optional 12 V DC input for systems that cannot feed an additional device. With it connected, the unit should take next to nothing from the line.
- USB for flashing and service. The line is not isolated from the heat pump's electronics, and a technician will plug in an earthed laptop while the unit is on the wall. That must neither damage anything nor stop the bus.

**Mechanical.** The board fits an 86 × 86 mm surface housing: at most 80 × 80 mm, and 14 mm deep including the display. It covers a standard round wall box with screws at 60 mm centres; the wires come through the middle. Expect foil insulation or metal studs behind the antenna.

**Conditions.** 0 to 40 °C indoors. Assume surges coupled from the mains cable, and connection with the line live.

Energy storage, converters, sensors and layer count are your decisions. Protocol and enclosure are ours.
