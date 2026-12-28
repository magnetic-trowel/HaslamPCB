# Pulse tester for power inductors: saturation and real core loss

An LCR meter tells me what an inductor does at 10 mA, which is no help when it will carry 40 A in a switching converter. Core datasheets give loss for the material with sine waves, not for my gapped, hand-wound part with a square wave across it and DC running through it. I want a bench board that hits the finished inductor with a short burst of real converter waveform, records voltage and current, and hands the record to a PC, which does the maths and the plots.

## The two tests

**Saturation.** One voltage pulse, current ramps up, I get inductance against current to 60 A.

**Core loss.** A first pulse takes the current up to a chosen DC level, a few square-wave cycles let it settle, and the last cycle is the one we measure. Energy lost is the area of that cycle's loop. The positive and negative volt-seconds across the part must match closely, or the loop doesn't close and the answer is nonsense. Switch and diode drops are enough to spoil it at low voltage, so I need to be able to trim for that.

Bursts last at most 400 µs and repeat a few times a second, so nothing heats up, my core included.

## Range

| | |
|---|---|
| Inductance | 1 µH to 1 mH |
| Drive voltage | 10 to 200 V, set from the PC |
| Current | up to 60 A peak, DC level plus ripple |
| Square-wave frequency | 20 to 500 kHz |

The biggest job, 1 mH to 60 A, stores 1.8 J, and I'd like the bank to sag no more than about 10 % while supplying it. Small inductors will be run at lower voltages.

## The accuracy problem

Core loss is a sliver of in-phase power on top of a large reactive swing. At 500 kHz, one nanosecond of delay between the voltage and current channels is 0.18 degrees. For a part with a Q of 100 that alone is a 30 % error in loss. I'm after 10 % on loss for a Q up to 50 at 500 kHz, which I reckon means the channels agree to about 200 ps after calibration, and stay there as the board warms up. I'm happy to calibrate against a known air-core coil; I'm not happy to do it every ten minutes. Watch the current sensor in particular, since any stray inductance in it looks exactly like a timing error.

I need to see the waveform inside each half-cycle at 500 kHz, not just its average, and both channels must be sampled at the same instants. Give both channels ranges, so that a 10 V, 2 A test isn't lost in the bottom few codes. The inductor needs its own voltage sense connections, separate from the current terminals.

All this sits on the same board as switches swinging 200 V in tens of nanoseconds, and the interesting part of the record starts right after each edge.

## When it goes wrong

It will, regularly. A core that saturates loses most of its inductance, and a gentle ramp becomes almost a short: 0.5 µH at 50 V climbs 100 A every microsecond. The current limit has to act in hardware within about 300 ns, whatever the software is doing, and the board has to survive someone clipping a dead short across the terminals with the bank at 200 V. Opening the switches with 60 A flowing in the part mustn't destroy anything either.

The charged bank holds around 10 J at up to 200 V, which can kill. I want a lid switch input that stops the pulses and brings the bank below 50 V within two seconds, a bleed that still works with the power off, and a lamp that shows real voltage on the bank, not what the firmware believes.

## Connections and box

- Power from a 24 V, 3 A desktop supply. The charger that makes the 10 to 200 V goes on this board.
- USB to the PC, isolated from the power section. A record has to transfer in under a second.
- Screw terminals that take 60 A pulses and M5 ring lugs, plus the two sense connections, on the front edge.
- An external trigger output, 3.3 V logic, for my own scope.

It sits on a bench at room temperature under a hinged clear lid. Up to 200 x 150 mm is fine. Four layers or six, your call.

## Up to you

The bridge arrangement, the kind of switches, how you sense current, the converters and sample rate, and whether an FPGA or something simpler does the timing and capture. I need pulse edges placed in steps of 2 ns or finer; 10 ns is already 1 % of a half-cycle at 500 kHz.

No winding-loss separation, no temperature-controlled core holder, no screen.
