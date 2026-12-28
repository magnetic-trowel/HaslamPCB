# Waist-worn voice amplifier with 5 Hz anti-howl shift

**Use:** person with Parkinson's, voice too quiet across a dining table. Headset microphone, belt-worn speaker.

**Input:** two-wire electret headset, 3.5 mm jack, about 1 mV rms for soft speech.

**Output:** 4 ohm speaker on short leads. 5 W on peaks, 0.5 W average while talking.

**Function:** shift the whole voice by about 5 Hz so the volume can go several dB higher before sound returning to the microphone builds into a howl. Speech band 300 Hz to 3.4 kHz. The unwanted sideband and any unshifted leakage must be at least 35 dB below the shifted voice, otherwise it warbles. All analog: no processor, no start-up wait, no audible delay.

**Controls:** volume knob with off position; internal switch to bypass the shift for comparison.

**Power:** lithium-ion, 8 hours of mixed talking and listening, USB-C 5 V charging. Low-battery light.

**Size:** 90 x 60 mm board, jack and knob on the top edge.

**Known problem:** the last prototype hissed, and buzzed on loud words. The microphone input sits centimetres from a switching amplifier drawing bursts from the same battery. In silence, at normal volume, any hiss left should be the microphone's own, not the electronics'.

Trimming at assembly is acceptable, two adjustments at most.
