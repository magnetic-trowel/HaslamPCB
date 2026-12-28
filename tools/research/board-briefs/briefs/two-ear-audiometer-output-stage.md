# Audiometer board for two ears and a bone vibrator

Hearing checks in village halls need real silence between the tones, and I can't get it. The outreach group I help wants an open board that plugs into a laptop, makes calibrated tones and finds the faintest one a person can hear. My sound-card version was hopeless: people could hear the hiss, so they were never really listening to silence.

What plugs into it:

- Left and right audiometric earphones, 10 ohms each, on two separate mono 6.3 mm jacks. They give about 127 dB SPL for 1 V rms, so 1 V rms is all either one needs.
- A bone vibrator on a third jack, also around 10 ohms, up to 1.5 V rms.
- The patient's push button, on a 3 m cord.
- The laptop, over USB-C. That's also the only power, and I'd like to stay inside 5 V, 500 mA.

The tones are the usual ones from 250 Hz to 8 kHz, in 5 dB steps. At 1 kHz the loudest level I need, 100 dB HL, works out at roughly 0.1 V rms. The faintest, -10 dB HL, is about a third of a microvolt. Low tones need more drive for the same HL number. I'd like each step correct to 1 dB at the jack, and distortion under 0.5 % at the loud end. Tones should fade in and out over 20 to 50 ms, and changing level must never click, because a click tells the patient that a tone is coming.

With no tone playing, or only a faint one, I'd like less than 1 µV rms of noise at an earphone jack across the audio band, and no single whine or hum component above 0.1 µV. This is where I'm stuck: turning the tone down digitally does nothing for whatever hiss the amplifier makes by itself.

The two ears have to run at the same time with different signals. While one ear or the bone vibrator is being tested, the other ear often gets loud masking noise, a band of noise centred on the test tone. Whatever leaks electrically from one output to another should be at least 80 dB down with everything plugged in.

Two safety things. First, nobody should get a bang in the ear. All three outputs must be physically disconnected at power-up, during a reset, when USB is pulled and if the firmware hangs. No software mistake should be able to hold an earphone above 1.2 V rms for more than a tenth of a second, or put DC through it. Second, the laptop may be on a cheap mains charger while the patient is wearing our transducers, so I want the patient side isolated from USB as if USB were mains. I know that puts a noisy little converter right beside a sub-microvolt output.

The controller can be anything with USB that makes the tones and masking noise without dropouts, reads the button to within 10 ms and stores a calibration table for each transducer. Please leave a way to measure each output with a meter so that calibration can be repeated yearly.

It'll live in a metal box about the size of a paperback, with the patient jacks on one long side and USB on the opposite one. Certification is somebody else's job. How would you split the range between the converter, the amplifiers and whatever comes after them?
