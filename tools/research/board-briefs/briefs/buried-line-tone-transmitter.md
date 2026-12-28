# Tone transmitter for tracing buried pipes and cables

My crews mark out buried services before the digger arrives. When the transmitter is dead, nobody digs, and ours die for two reasons: somebody clips onto a cable that turns out to be live, or the battery is a sealed special that nobody charged. I want a replacement board that fixes both.

It puts a tone on a pipe, tracer wire or dead cable through a clip lead and a ground stake. The receivers we own expect 512 Hz, 8.192 kHz, 32.768 kHz and 65.536 kHz. Power is adjustable up to 10 W, but the radio rules hold 65 kHz to 1 W. Output is never more than 50 V or 1 A rms, so full power is available from about 10 to 250 ohms.

The ground doesn't give us tidy loads. Dry stakes read kilohms, a long cable looks capacitive, and a looped wire can be 10 ohms in series with 200 µH. The unit should tune itself within a couple of seconds and retune if the line changes. It must show the real line current at the tone frequency, 5 mA to 1 A, within 5 %, because that tells the crew whether to trust the trace.

Each frequency is an exact multiple of the ones below, so a dirty 8 kHz tone appears on the 33 kHz receiver as a line that isn't there. Keep line-current harmonics at least 50 dB down.

It must check the line before driving it and refuse, beeping loudly, above 30 V, AC or DC. It must sit clipped across 250 V AC mains indefinitely without damage, and disconnect itself if the line goes live mid-job. A fuse is the last resort, not the plan. Nothing else the operator touches may become live.

Power is an 18 V cordless-tool battery, 15 to 21 V, swapped on site and charged elsewhere. I want five hours at 10 W from a 5 Ah pack, undervoltage cutoff, and reverse-connection protection.

Controls are three buttons, a buzzer and a small display module on a cable. The case is sealed plastic with no vents, used from -20 to 45 °C and dropped often, so support anything heavy. Custom magnetics are acceptable. Topology, tuning and processor are your decision.
