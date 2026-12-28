# OCT digitizer that takes its sample clock from the laser

The laser in our swept-source optical coherence tomography rigs supplies a "k-clock" whose cycles are evenly spaced in optical frequency, so sampling the detector on that clock removes a resampling step from our processing. The digitizers we tried lose lock on it. We want one board that takes detector, k-clock and sweep trigger, and streams lines to a PC.

**Signals in** (coax, about 1 m each)

- Detector: single-ended output of our balanced receiver, 50 ohm, 1 Vpp full scale, 1 MHz to 200 MHz.
- K-clock: 50 ohm, AC-coupled sine, 0.5 to 1 Vpp. During a 5 µs sweep it runs from 200 MHz up to 500 MHz and back down, averaging about 350 MHz. It starts at full amplitude at the same optical frequency every sweep, so its first cycle is our reference. Between sweeps it vanishes, leaving noise and a slow wander.
- Sweep trigger: 3.3 V logic, 100 kHz, arriving at least 100 ns before the k-clock is usable. It has no phase relation to the k-clock.

**Conversion**

- 12 bits, one sample per k-clock cycle, one channel.
- At least 56 dB signal-to-noise with a clean 200 MHz tone at the input and a clean 500 MHz clock.
- The clock path may add no more than 1 ps rms of jitter anywhere in the sweep, including the slow end, where a small sine crosses zero lazily.
- The deepest fringe we care about sits at 0.4 of the clock frequency at every instant. Tell us where you put the input filter corner and what then folds back at 200 MHz.

**Clock gaps**

- The converter has to keep running between sweeps, so a local clock fills in. No runt or double pulses at either handover.
- Each line must begin on the same k-clock cycle, sweep after sweep. A slip of one sample wrecks our phase measurements.
- The frequency moves by 2.5 to 1 in a couple of microseconds, and data capture must survive that.

**Delay**

- Detector and clock arrive through different fibres and electronics. We need to trim their relative delay over 5 ns in steps of 50 ps or finer, and the match must then hold within 100 ps across the whole clock range. A trim that changes with frequency blurs the image in depth.

**Data out**

- USB 3 at 5 Gbit/s on a Type-C or Type-B socket. Roughly 1,750 samples per line at 100,000 lines per second is 260 MB/s if packed to 12 bits, continuous.
- The PC sometimes stops listening for 20 ms. No line may be lost when it does.
- Each line carries a counter and a flag for a missing or short k-clock.

**Power and mechanics**

- 12 V, 2 A desktop supply. We expect 6 to 10 W, and a small fan in the box is acceptable.
- Three SMA connectors on the front edge, USB and power at the rear. JTAG for the FPGA inside.
- Bench use, 15 to 35 °C.

The same board holds a fast converter, an FPGA, memory and several switching supplies. Anything they put on the k-clock before it is squared up becomes sampling jitter and shows as haze in the image.

FPGA family, converter, memory and USB device are open. We can supply the converter if the assembler does not stock it. Laser control and image processing are not part of this.
