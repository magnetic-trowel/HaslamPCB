# 25 W polar SSB transmitter board for 40 m

A transmit board for portable voice operation from a 13.8 V battery. The DSP splits speech into phase and envelope: phase steers a synthesizer that drives a switched-mode final, and a fast buck converter supplies that final with the envelope. The aim is 25 W without a linear amplifier's heatsink, and a cleaner signal than the popular 5 W experiments, which manage about -33 dBc third-order distortion.

**Radio**
- 7.0 to 7.3 MHz, USB and LSB, 300 to 2700 Hz audio. One band only.
- 25 W PEP into 50 ohm at 12.5 V input or more; reduced power down to 11 V is fine.
- Two-tone IMD3 of -38 dBc or better at full PEP, each product relative to one tone.
- Carrier, unwanted sideband, harmonics and every other spurious product at least 50 dB down. The legal floor here is 43 dB.
- Frequency within 20 Hz over 0 to 45 °C.

**Envelope supply**
- Follows from nearly zero to nearly the full battery voltage. A two-tone envelope touches zero with a sharp corner, so its bandwidth has to be many times the audio's: flat to about 20 kHz with the final as load.
- Peak load about 2.5 A. Whatever switching ripple survives goes out on the air as sidebands, and the 50 dB figure applies to those too.

**Phase and timing**
- Envelope and phase must meet at the final within about 5 µs, stable over temperature and signal level. Fixed delay can be trimmed in firmware in steps of 1 µs or less.
- A few thousand phase updates a second is what holds the small rigs back. Plan for around 48,000 a second, evenly spaced.

**Processor and connections**
- I write the firmware and am at home on STM32G4 and RP2350; pick either, or argue for something close to them.
- Electret microphone and PTT on one jack, plus a line-level input for digital modes.
- USB-C for firmware and control. It will be plugged into a grounded laptop while transmitting.
- One SMA to the antenna and one to the receiver, with transmit/receive switching on the board. The receiver must be protected during transmit.
- Forward and reflected power readings, and some way for firmware to observe the transmitted envelope so I can linearise it.

**Power and survival**
- 11 to 15 V on 1 m of cable, hot-plugged and occasionally reversed. About 2.4 A at full carrier, so overall efficiency near 75 %.
- Survives an open or shorted antenna at full drive, and a firmware crash with PTT down. In many such finals the drain swings to several times its supply even on a good day.
- Must hold a full carrier for 60 s in 40 °C air, with the lid of a small aluminium case as the only heat spreader. No fan, no finned heatsink.

**What I expect to go wrong**
- The microphone gives a few millivolts and shares the board with a fast 2.5 A switcher and 25 W of RF. On my prototype, RF got into the audio.
- Drive leaking through the final when the envelope is near zero fills in the nulls and spoils the distortion figure.

The final's topology and devices, the converter's frequency and filter, and the output network are open. Four layers are fine. A display, tuning knob and receiver are out of scope.
