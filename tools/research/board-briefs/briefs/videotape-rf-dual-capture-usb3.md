# Dual RF digitizer for archiving videotape

People who rescue old tapes now skip the VCR's own video circuits. They take the raw FM signal off the head amplifier, record it, and decode it in software. The usual rig is an ADC board stacked on an FPGA board with a capture dongle behind it. I want one board with one cable to the PC.

There are two BNC inputs, one for video RF and one for hi-fi audio RF. Each is sampled at 40 MSPS, 12 bits, from one low-jitter clock. The useful band is 100 kHz to 12 MHz, flat within 1 dB. DC response isn't needed. Energy near 28 MHz and above folds back into that band and should be at least 30 dB down. Decks differ, so full scale needs to go from about 100 mV to 2 V peak to peak in steps set from the PC, with 50 or 75 ohm termination and a clip light per channel.

A header serves an external audio ADC: 5 V at 50 mA, a 10 to 20 MHz clock divided from the sample clock so sound can't drift over a four-hour tape, and four 3.3 V logic inputs captured alongside the RF.

The stream must never lose a sample. With the logic bits it is 160 MB/s if packed the easy way, which rules out USB 2. PCs stall, so I want a quarter of a second of buffering, and an error flag if it ever overflows. Everything runs from the USB-C port within 900 mA at 5 V.

What makes this hard is that buffer memory, a 5 Gb/s link and switching supplies sit beside a front end looking at 100 mV. Discrete spurs in the FM band decode as patterns in the picture. With the memory and link running flat out I want 62 dB SNR at the 2 V range and no spur above -75 dBFS from 1 to 8 MHz. The second problem is outside the box: the PC is earthed, the VCR often is not, and the current between them flows along the coax shield.

FPGA, memory and USB bridge are your choice, provided they are in stock and the FPGA tools are free. BNCs go on one end, USB on the other.
