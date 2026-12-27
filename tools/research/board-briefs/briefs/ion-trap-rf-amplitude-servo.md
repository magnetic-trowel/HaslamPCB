# RF amplitude servo for an ion trap

The secular frequency of our trapped ions follows the RF voltage on the trap, and that voltage wanders by parts in a thousand over an afternoon. We need a board that measures the RF at the resonator and trims the drive to hold it constant: better than 10 ppm drift over an hour, in a lab whose temperature moves by about 1 °C in that time.

The trap runs at one fixed frequency, 22 MHz now and 15 to 40 MHz for the next one. A helical resonator steps the drive up to a few hundred volts. Inside its shield a 1:100 capacitive divider already gives us 1 to 3 V peak. That node looks like a 20 pF source, so whatever the board hangs on it becomes part of the divider ratio. (The divider's own drift is ours to fix.) The board will bolt directly to the female SMA on the resonator can, with no cable.

The drive arrives at 0 dBm from a synthesiser on 50 ohm SMA. It leaves on another, at up to -6 dBm, to a power amplifier with 38 dB of gain. We want the noise on the trap voltage reduced by 30 dB at 100 Hz. The loaded resonator Q is about 300, which adds a pole near 35 kHz, so make the loop gain adjustable.

The amplitude set-point comes from a Raspberry Pi over SPI on a ribbon cable, in steps of 10 ppm of the working level or finer. The Pi's ground is filthy and must not join ours. A BNC carries the buffered error. Power is a linear bench supply, ±15 V at up to 300 mA.

Two warnings. At the detector 10 ppm is about 20 µV. A bare diode's forward drop moves at least fifty times that per degree, and a warm part nearby can fake an amplitude change. Drive signal leaking across the board into the detector does the same.

If the pickup is lost, the servo will ask for full power, and that can arc the trap. The drive must fall to minimum instead, and stay there until someone resets it.

Detector type, gain element, and whether any of it is held at constant temperature are your choice.
