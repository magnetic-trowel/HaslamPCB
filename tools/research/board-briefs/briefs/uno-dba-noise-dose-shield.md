# Workshop noise-dose shield for the Arduino Uno

Our makerspace has a planer, two extractors and an argument about whether people need ear protection all day. I teach the Saturday electronics group, and we'd like to settle it with an Arduino Uno R3 and a shield that does the difficult part of a sound level meter in analog circuitry. The sketch should only read one voltage ten times a second, take its logarithm and add up the day's dose. The group can follow that. They can't follow filters and running squares in code.

**What the shield gives the Uno**

- One slow voltage proportional to the A-weighted sound pressure, true RMS, with the "slow" one-second averaging that sound level meters use. 105 dBA should sit near the top of the Uno's 0 to 5 V analog range.
- One digital line, with an LED, that says the signal is clipping. A clipped reading is too low, which is the dangerous direction.

**How good**

Within 2 dB from 75 to 105 dBA at 1 kHz after calibration, and within 3 dB of the standard A curve from 63 Hz to 8 kHz. Hammering and a planer are nothing like a sine wave, so peaks four times the RMS value must be measured properly, even at 105 dBA.

**What has caught us before**

Extractors rumble. There can be far more energy at 30 Hz than anywhere else, and although A-weighting removes it, it still has to get through the first amplifier. The Uno's 5 V also carries noise from the processor and the USB port, and at 75 dBA the microphone gives less than a millivolt.

**Microphone and fit**

We have a borrowed calibrator that slips over a microphone and makes 94 dB at 1 kHz. The microphone should therefore stand clear of the board on a short lead, and one trimmer reachable from the edge sets the reading.

Standard Uno R3 shield outline with stacking headers. A data logger shield that uses the SPI and I2C pins goes on top, so leave those free. Everything runs from the Uno's 5 V pin. Nothing may touch the Uno's metal USB socket underneath. Parts we can rework with an iron, please.

This is for teaching and for deciding when to look further, so it needn't be a certified meter. Display, storage and the dose sums are ours, and the microphone type is yours.
