# Four converters, one input: lab board for a mixed-signal course

**Interfaces and limits**

| | |
|---|---|
| Signal in | BNC, 0 to 2.5 V, high impedance, survives ±15 V |
| Clock out | BNC, 3.3 V logic, so a scope can trigger on conversions |
| Data and power | USB-C to a laptop, 5 V, at most 500 mA |
| Scope points | About 30 loop posts, labelled |
| Outline | Within 200 x 150 mm, to fit the storage trays |

Third-year students keep mixing up converter types in our teaching lab, because every ADC they meet is a black square. This board takes the signal from one BNC to four converters built in the open, from op-amps, comparators, analog switches, resistor networks and plain logic. No ADC chips anywhere in the four signal paths. We need twelve boards, each used by two students with an oscilloscope, a function generator and a laptop.

**The four**

1. Flash, 4 bits, about 2 MS/s. All comparator outputs visible as a thermometer on LEDs, then encoded.
2. Successive approximation, 8 bits, about 50 kS/s, no missing codes. The trial voltage must be on a post.
3. Dual slope, 12 bits, 10 readings per second, with the integration time selectable to reject 50 or 60 Hz.
4. Delta-sigma, second order, one-bit, clocked near 512 kHz for a 1 kHz band. I'd like 80 dB signal to noise in that band. Both integrators and the bitstream go to posts.

All four use a single 2.5 V reference and divide down a single master clock. Sharing is deliberate: comparison is only fair that way, and interference between them is one of the experiments. Each converter therefore has a switch that stops it. With all of them running, the delta-sigma's noise should rise by no more than 3 dB, and the others should keep their stated resolution. If the first group to try it finds a 20 dB difference, I've bought a lesson in layout instead of in converters.

**The microcontroller listens.** It collects codes and the raw bitstream and sends them to the laptop, where our Python scripts draw spectra and histograms. It must not run the conversions: the sequencing belongs in logic students can probe. Full-speed USB can't carry the flash output continuously alongside the rest, so send that in bursts of 16,384 consecutive samples. The slower three should stream without gaps. Any inexpensive microcontroller with native USB will do.

**Single step.** For demonstrations, I want the successive approximation converter to run at about two bit decisions per second on a DC input, with an LED per bit. Whatever holds the sampled voltage at full speed probably won't hold it for five seconds. Find a way round that.

**Where I expect trouble**

- Everything comes from a laptop's USB port. The op-amps may want more headroom than 5 V gives, which would mean converters making rails beside a circuit that resolves 100 microvolts.
- The four treat the reference very differently. The flash ladder is a steady load with fifteen comparators kicking it. The delta-sigma pulls charge in a pattern that follows the signal, and that turns into distortion instead of noise.
- The delta-sigma's feedback timing matters as much as its voltage. At this clock rate, about half a nanosecond of jitter uses up the whole noise allowance, so a clock taken from a microcontroller's PLL makes me nervous.
- The dual-slope integrator works over tens of milliseconds. Leakage, flux residue and the memory effect in its capacitor all bend the result. Please put that capacitor in a socket: swapping a good film type for a poor ceramic is an exercise.
- The most instructive nodes are the most delicate ones. Students will hang a 10x probe, 15 pF, on a summing junction. Readings must stay within the stated resolution when they do, and nothing may oscillate. They'll also short neighbouring posts with the probe's ground clip, and that must do no harm.

**Presentation.** The board is its own block diagram: input on the left edge, one converter per band, USB on the right edge, names and signal flow printed on the silkscreen. Posts need room for a probe hook and a nearby ground loop. Parts on the top side only.

It runs in an ordinary classroom, 18 to 28 °C, bare on standoffs. Parts for one board should stay below about 60 euros.

Topologies inside each converter are yours, switched-capacitor or continuous-time included. So are the supply scheme, the logic family and how the four are kept out of each other's way. Laptop software and the lab handout are mine.
