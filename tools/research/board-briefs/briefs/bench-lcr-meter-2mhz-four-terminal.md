# LCR meter main board, 50 Hz to 2 MHz, four BNC inputs

Interfaces first:

- Front edge: four BNCs at 22 mm pitch, left to right low drive, low sense, high sense, high drive, because our existing test fixtures plug straight on. Shielded Kelvin leads up to 1 m are used as well.
- USB-C: power and data. Total draw under 1 A at 5 V.
- Ribbon to the front panel: small SPI colour display, rotary encoder with push, five keys.

A power-electronics workshop needs to know what an inductor or capacitor does at the frequency the converter runs at.

Limits:

- Test signal 50 Hz to 2 MHz, at 0.1, 0.3 or 1 V rms from 100 ohms. DC bias 0 to 5 V for capacitors. No current bias for inductors.
- Impedance displayed from 100 milliohms to 10 megohms.
- Basic accuracy, at 1 V with a fixture fitted, 0.1 % between 10 ohms and 100 kilohms from 100 Hz to 10 kHz, the same up to 10 kilohms at 100 kHz, and 1 % at 2 MHz between 10 ohms and 10 kilohms.
- Loss factor error under 0.001 at 100 kHz and 0.01 at 2 MHz. That is roughly a nanosecond between the voltage and current channels.
- Two readings a second or better at 1 kHz and above.

Open, short and load corrections in firmware remove fixed errors. Drift, and anything that changes with range or signal level, is the hardware's job.

The hard spot is the low side. The current input should stay near zero volts at 2 MHz while an arbitrary capacitor plus a metre of cable hangs on it, and it must stay stable. Range switching adds stray capacitance at the same node, where a few picofarads matter. The cable shields carry the return current of the measurement, so the BNC shells are part of the circuit. The display, USB and supply converters share this board and their noise must not land on a tested frequency.

Somebody will connect a charged capacitor. Survive 47 uF at 50 V on any terminal pair, without protection parts spoiling the accuracy.

Signal generation, detection method, converters, processor and internal rails are your choice. Grounded metal case, 15 to 35 C.
