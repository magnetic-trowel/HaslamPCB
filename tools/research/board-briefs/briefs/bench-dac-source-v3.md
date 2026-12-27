# Four-channel precision voltage source for the optics bench

I look after a university optics bench where four instruments are tuned by a control voltage: a piezo amplifier, two tunable filters and a magnet supply. Today they are fed from knobs and an old plug-in card. I want one small box that puts out four programmable voltages, each anywhere from -10 V to +10 V, set from a laptop. It will play arbitrary waveforms at 1 MS/s on every channel at once, and do holds that last for days.

What matters at the output connectors:

- 16-bit steps over the full span, about 0.3 mV each
- within 1 mV of the set value after we calibrate it against our bench meter
- drift of no more than 50 µV per °C (5 ppm of 10 V), everything included
- noise below 50 µV rms from 10 Hz to 10 kHz
- full ±10 V sine waves up to 100 kHz, with harmonics and leftover sampling images at least 60 dB down
- swinging one channel over its full range shifts the others by less than 100 µV once settled

When I send a new set of values, all four outputs should change within 50 ns of each other.

The loads are 2 kΩ or higher, with up to 1 nF of coax and input capacitance, so 10 mA per channel is plenty. A shorted output must do no harm, for as long as it takes somebody to notice.

The four instruments share a ground in the rack, so the outputs can share one common. That common must be isolated from both the computer and the power supply. The last source we tried tied it to USB ground, and we could see mains hum and laptop hash on the filters. Bear in mind that whatever carries power across the isolation will be switching a few centimetres from the outputs, and neither its ripple nor its common-mode current should come out on the coax. It also makes heat, on a board where drift counts.

Power is a 12 V, 1 A plug-in supply, the cheap switching kind. USB-C is for data only, because the outputs must hold their last value when the laptop sleeps or is unplugged. The waveforms are streamed from the laptop without a break, all four channels at full rate, and the board must ride through 20 ms gaps in the USB traffic. My firmware is for STM32, so please stay in that family.

At power-up, power-down and firmware reset the outputs must stay near 0 V. The piezo does not forgive a jump to full scale.

The board slides into an extruded aluminium box and can be up to 100 mm wide and 160 mm long. The four outputs are BNCs along one 100 mm end, with their shells insulated from the box. Power and USB are at the other end. There is no fan, the lab stays between 18 and 28 °C, and I can give it half an hour to warm up.

DAC, reference, output stage and isolation method are your choice. Four layers are fine.
