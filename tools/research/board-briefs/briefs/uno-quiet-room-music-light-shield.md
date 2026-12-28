# Uno shield for lights that follow quiet music

The seven-band analyser shield I used to teach with needed music at a level nobody could talk over before the LEDs did anything. I'd like a replacement for the Arduino Uno R3 that responds to a radio playing softly across the room.

**Sound in.** An electret microphone on the shield, plus a 3.5 mm stereo jack that takes over when something is plugged in. Mono is fine. At 55 dB SPL a typical electret capsule gives around 70 µV RMS; at 95 dB it gives 100 times that. The line input will see anything from 100 mV to 1 V RMS. Over all of that the Uno's ADC should get a signal filling at least a quarter of its range and never clipping for long. The gain has to adjust itself, but slowly enough to leave the beat in the music.

My sketch does the beat and spectrum work with the ADC running freely at about 9.6 kHz, so anything well above half that has to be filtered out before the pin.

**Lights out.** One WS2812B strip of 60 pixels on a three-way screw terminal. The code caps it at 2 A. That is too much for USB or the Uno's regulator, so the shield needs its own 5 V supply input. In normal use this also runs the Uno. While I'm programming, USB is plugged in as well, sometimes with the strip supply off, and neither supply should push current into the other or into an unpowered strip.

**The awkward part.** The strip steps between almost nothing and 2 A in time with the music. The microphone signal is tens of microvolts and the ADC is referred to the same 5 V unless you arrange otherwise. If the lights leak into the audio they trigger themselves, and the shield will happily dance in a silent room. That is my acceptance test: silence, strip flashing at full current, and nothing in the samples that the code could mistake for a beat.

Standard R3 outline and headers. It covers the Uno's USB socket and power jack, so mind what hangs underneath, and leave me a reset button. Nothing stacks on top. Two layers, and I'd like I2C left free for a display.
