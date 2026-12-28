# Function generator that plugs onto a Pico

Every bench in our lab has a scope and a multimeter, but there are three signal generators between twenty of us. I want a board I can push a Raspberry Pi Pico into.

It should make sine waves up to 500 kHz, and triangles and arbitrary shapes up to 50 kHz, through a BNC. Output goes up to ±10 V into 1 kohm or more, DC coupled. Amplitude is set in firmware and an offset knob moves the wave up or down; signal plus offset never needs to pass ±10 V. For a 10 kHz sine at full size I'd like everything that isn't the sine at least 50 dB down.

Power is only the Pico's own USB port, 500 mA at most, so the plus and minus supplies come from laptop 5 V. That's what I expect to go wrong: the 5 V is dirty, the Pico's 3.3 V is not much better, and the switcher sits right by the output.

The waveform must come from the Pico's digital pins through resistors, not a DAC chip, because that's what my project report is about.

Someone will connect the BNC to a live bench supply. It should survive ±24 V and a dead short for as long as they last, with USB plugged in or not.

Pocket size. I need to reach the USB socket and BOOTSEL button with the Pico fitted.
