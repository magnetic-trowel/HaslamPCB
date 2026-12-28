# 16-channel EEG replay source for testing headsets

Testing a brain-computer interface headset on people is slow and never the same twice. This unit stands in for the head: it plays recorded EEG into our amplifier (ADS1299 based) so firmware changes can be compared run against run.

What it must do:

- Play 16 independent channels from a laptop over USB at 250 to 1000 samples per second, up to ±1 mV relative to a reference electrode. All channels change together, within 10 µs.
- Present a contact impedance of about 5, 20 or 50 kohm on every electrode, reference and bias included, selectable while playing.
- Disconnect any electrode on command. Its neighbours should not shift by more than 1 µV.
- Lay 50 or 60 Hz hum on the whole head relative to the amplifier, adjustable from nothing to 50 mV rms. It must be coupled as weakly as on a real body, so that the amplifier's bias electrode can fight it.

Noise is the reason for a custom design. A published unit we studied managed only 16 dB signal to noise, while the interesting activity is around 10 µV. We need no more than 0.2 µV rms between any channel and the reference, 0.5 to 100 Hz, all at 5 kohm, measured with USB running. That is about what our amplifier contributes. Gain should match within 1 % between channels.

The converters and the USB link swing volts a few centimetres from microvolt outputs. One nanoamp of leakage through 50 kohm is 50 µV. The amplifier under test is often battery powered and floating, sometimes not, so the head side must be isolated from the laptop. Otherwise the laptop's ground noise becomes our hum.

Electrodes leave on one 20-way 0.1 inch ribbon header: 16 channels, reference, bias, amplifier ground (the hum's return) and one spare. A 3.3 V logic output, isolated from laptop and head, marks the start of each recording. Everything runs from the USB port, 5 V at 500 mA at most.

It lives on a lab bench in a small metal box, USB and electrodes at opposite ends. This is test equipment only and never connects to a person. Electrode DC offsets are not needed. Converter type, processor and the hum circuit are your choice.
