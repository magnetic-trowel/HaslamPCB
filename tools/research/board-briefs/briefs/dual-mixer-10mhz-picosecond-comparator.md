# Dual-mixer comparator for two 10 MHz oscillators

My interval counter is a thousand times too coarse to compare rubidium and quartz standards. This board beats both oscillators against a third one, 10 Hz away, and gives the counter two slow square waves. One picosecond between the oscillators becomes one microsecond at the outputs.

**Connections**
- Two inputs under test: 10 MHz sine, 50 ohm, +5 to +13 dBm, SMA
- Offset oscillator: 10 MHz plus 10 Hz, 50 ohm, about +10 dBm, from my synthesiser
- Two logic outputs, at least 2 V into 50 ohm, 1 m of coax to the counter
- 15 V from a linear wall supply, 400 mA available

**Performance, same source split to both inputs**
- Allan deviation of 3 x 10⁻¹³ or better at 1 s
- Under 10 ps peak to peak overnight at ±2 °C
- Exactly one clean edge per beat cycle

**What makes it hard**
- A 1 V peak-to-peak beat crosses zero at only 31 V/s. There, 31 µV of noise or drift is a picosecond.
- The two oscillators must not hear each other. Leakage at -80 dB still pulls the phase by up to 1.6 ps.
- Warming one channel more than the other looks like clock drift.

**Also**
- My counter misreads when start and stop nearly coincide; let me move one output by half a beat.
- Closed die-cast box, no processor.
