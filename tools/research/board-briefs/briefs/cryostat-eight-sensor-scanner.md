# Eight-channel thermometer scanner for a 4 K cryostat

One board, in a shallow 1U rack tray.

**Interfaces**

- Sensors: two 25-way D-sub sockets on the rear, four channels each. Every channel has I+, I-, V+, V- and its own screen. We make the cables, so the pin order is yours.
- Data: 10/100 Ethernet, rear. Plain text over TCP to the lab PC.
- Power: 24 V DC from the rack, 18 to 30 V, 5 W at most.
- Front: one status light per channel.

**What is on the other end**

Any channel can hold either type, chosen from the PC, with no jumpers.

| | Silicon diode (DT-670) | Resistive chip (Cernox CX-1050 and similar) |
|---|---|---|
| Excitation | 10 µA, fixed, one direction only | current chosen to keep the sensor at or below 10 mV, reversed |
| Signal | 1.6 V at 4 K, 0.56 V at 305 K | 60 ohm warm, about 3.5 kohm at 4 K; allow for 10 kohm |
| Slope | 32 mV/K at 4 K, 1.7 mV/K at 77 K | 1.1 kohm/K at 4 K, 2.4 ohm/K at 77 K |

The resistive currents therefore run from about 1 µA to 170 µA. At 4 K, 10 mV is already some 30 nW of self-heating.

**Performance**

- 10 mK resolution at 77 K on both types. That is 17 µV on top of a volt for the diode and roughly 1 µV for the chip.
- 1 mK resolution on a chip at 4 K.
- All eight refreshed every 4 s, whatever the mix.
- Diode voltage within 100 µV and resistance within 0.1 %, over 18 to 28 °C for a year after calibration. Calibration constants stay on the board.

**Wiring and what it does to the signal**

5 m of screened twisted pairs to the cryostat, then 2 m of very fine phosphor-bronze wire inside, up to 50 ohm per conductor. Between room temperature and 4 K each pair collects several microvolts of thermal EMF, which drifts as the helium level moves. Reversal removes that on the chips. The diodes can't be reversed, so offsets added there must be small and stable.

Our present trouble is radio pickup. A pump inverter and an RF amplifier stand nearby. A few tens of millivolts of interference gets rectified in a diode and reads as a warmer sensor, and in a chip it is real heat. Averaging recovers neither. The board's own Ethernet, processor and power converter must not add to it. Any filtering must still have settled when a 10 kohm sensor is read.

The cryostat is earthed through its pumping lines and the rack is earthed elsewhere. All sensor circuits must float from both the 24 V supply and the network. The eight channels may share one floating common.

**Behaviour we rely on**

- A chip must never receive diode-level compliance and current by accident: not at power-up, not when switching channels, not when software crashes.
- Open, shorted or swapped leads are flagged on that channel, and the other seven keep reading.
- We hot-plug the D-subs.
- For the chips, send both polarities along with the result.

Whether idle sensors stay energised or are excited only during their turn is your decision. Tell us which. Converter, current source and switching devices are open too. Temperature curves are applied on the PC. No heater output.
