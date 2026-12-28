# 64-channel photoacoustic receiver, laser-synchronous, USB 3

Digitiser for a university imaging bench. A pulsed laser warms a tissue phantom, the phantom emits ultrasound, 64 transducer elements listen together. No transmitter, no high voltage.

**Interfaces**
- Array: 64 single-ended elements, 5 MHz centre, 3-7 MHz band, roughly 50 ohm, on 1.5 m of micro-coax. I will terminate the cable to suit your dense connector; every element brings its own shield.
- Laser: 5 V trigger output to the laser, and an input from a fast photodiode module (0-1 V into 50 ohm) marking when light actually left. Both coax.
- Host: USB 3, 5 Gb/s, Linux PC.
- Power: 12 V desktop brick, 4 A.

**Acquisition**
- 14 bits, 40 MS/s, every channel at once, 50 µs per shot, up to 1000 shots per second.
- Raw samples to the PC, no on-board averaging. Packed as 16-bit words that is 256 MB/s sustained. The PC sometimes looks away for 100 ms; no shot may be lost when it does.

**Limits that matter**
- Signals run from microvolts to a few millivolts. The board's own input noise must be at most 1.2 nV/√Hz at imaging gain. An extra preamplifier made our previous 8-channel box worse; justify any extra stage.
- We average up to 1000 shots. The time from light to first sample must be known or fixed within 1 ns rms. A free-running 40 MHz clock is 25 ns vague, which blurs the average.
- All 64 channels sampled together, to within 1 ns.

I have register code for the AFE5808A eight-channel ultrasound front end; that or similar is welcome. FPGA, memory and USB bridge are your choice.

**What worries me**
- When the laser fires, its supply throws a burst onto the array cables, up to about 10 V for half a microsecond. Inputs must survive and be back to normal within 2 µs, because shallow tissue arrives next.
- Anything locked to the shot does not average away. Digital activity, memory bursts and regulator ripple that repeat with the trigger appear as fixed stripes across the picture.

It lives in a 1U rack tray, array connectors at the front, everything else at the back, 30 mm clear height, in a 25 °C lab. A quiet fan is fine.
