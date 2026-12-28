# SYZYGY pod: dual 14-bit IF sampler with its own clock

**Purpose.** Digitise a 70 MHz IF, or the 2 m band at 144-148 MHz, by undersampling, on a hobbyist FPGA carrier. Clocking from the FPGA, as pods usually do, adds too much jitter up there.

**Inputs.** Two 50 ohm SMAs, transformer-coupled, usable 60-150 MHz. Full scale around +10 dBm or below. Band filters are external.

**Conversion.** Two channels sampled together, 14 bits, 125 MS/s. SNR at least 68 dBFS with a 144 MHz input near full scale; 270 fs rms of clock jitter alone caps that at 72 dB. Crosstalk below -75 dB at 144 MHz.

**Clock.** Low-jitter 125 MHz source on the pod. A third SMA accepts an external sample clock, 0 to +10 dBm; the unused source must not leak spurs into the active one.

**Carrier side.** SYZYGY Standard port, single width, Samtec QTE-020 on the pod. Serial LVDS data, about 875 Mb/s per pair, within the port's eight differential pairs. Converter registers readable and writable from the FPGA. The pod carries the SYZYGY DNA microcontroller, reports its loads and permitted I/O voltage, and drives nothing into the carrier until that voltage is present.

**Power.** Carrier 5 V and 3.3 V only, 1.5 W total. Assume tens of millivolts of switching noise on both.

**Mechanical.** SYZYGY pod outline and mounting holes; SMAs on the edge facing away from the carrier. Bench use, no fan.

Part choice open.
