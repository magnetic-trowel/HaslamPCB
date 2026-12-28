# Discrete op-amp on a DIP-8 plug

A complete single operational amplifier, built from transistors, that plugs into the DIP-8 socket of an old mixer or preamp in place of a 5534 or TL071 (standard single pinout; offset and compensation pins unused). For restorers who won't modify the host. No op-amp IC.

- **Supply:** ±9 to ±18 V. Idle 7 mA or less.
- **Output:** 600 ohm load to within 3 V of each rail, under 0.1 % distortion to 20 kHz at full swing. Survives a few seconds shorted to ground at ±18 V.
- **Input:** noise below 8 nV/√Hz at 1 kHz, bias current below 1 µA, offset below 3 mV without trimming or hand selection.
- **Stability:** unity gain, with 200 pF on the output. Host decoupling may be missing or 15 cm away.
- **Size:** up to 18 x 13 mm and 12 mm above the socket, because tall capacitors crowd most of them. Pins must not spread an ordinary IC socket's contacts.
- **Surroundings:** up to 50 °C, no airflow.

The difficulty is heat. At ±18 V it idles at a quarter of a watt, and the output stage adds more with the music. The input pair, a few millimetres away, shifts about 2 mV for each degree between its halves. I want less than 200 µV of offset movement between idle and full drive into 600 ohms.

Topology, compensation and transistor types are yours.
