# Two-channel room correction box, filters up to a million taps

Sits in a hi-fi rack between a streamer and a power amplifier and convolves both channels with the owner's own measured filters. No fan.

**Inputs**
- S/PDIF: one coaxial (75 ohm, 0.5 Vpp) and one optical, 44.1 to 96 kHz, 24-bit
- USB-C to a computer: stereo audio at the same rates, and filter upload

**Outputs**
- Balanced XLR, 4 V rms full scale, and RCA, 2 V rms, both live
- Amplifier inputs are 10 kohm or higher; cables up to 5 m

**Panel**
- Volume encoder, a button to step through four stored filter sets, a few status LEDs

**Power**
- 12 V DC wall adapter, assumed noisy. Budget 12 W for the whole box.

**Processing**
- 1,048,576 taps per channel, 32-bit coefficients. That is about 24 s of filter at 44.1 kHz and 8 MB per stereo set before any transform, and the signal history needs about as much again. Size memory and bandwidth for 96 kHz.
- A filter set is made at one sample rate; every input rate must still play correctly through it.
- Long linear-phase filters may delay as much as they like. With a minimum-phase filter for film, the box itself must add no more than 20 ms.
- Four sets survive power-off. Music within 10 s of switch-on.

**Audio target**
- 115 dB dynamic range, A-weighted, at the XLRs with the convolver running at full length.

This last point is what killed our prototype. Its FPGA and memory worked in bursts once per audio block, anywhere from 40 Hz to 1 kHz, so their supply current had a tone in the middle of the music. We could hear it through the DAC and see it as sidebands on its clock. The streamer's S/PDIF clock is not clean either, and must not set the noise floor.

The amplifier has no volume control and the speakers are expensive: no thump at power on, power off or loss of signal, and a corrupt filter file must never reach the output.

Processor or FPGA, RAM type, DAC, clocking scheme and supplies are your choice. All audio and digital connectors go on one rear edge. Room measurement and filter design happen elsewhere.
