# Guitar effects shield for the UNO R4

You know how every Arduino guitar pedal bolts on its own converter chips? The UNO R4 already has a 14-bit ADC and a real 12-bit DAC, so I'd like a shield that is just the analog bits around them. Guitar in, tremolo or fuzz or a short echo out, and I write the code. It should suit both the Minima and the WiFi version.

**In:** an ordinary electric guitar on a 6.35 mm jack. It wants to see 1 megohm or its top end goes dull. Soft picking is tens of millivolts and a hard strum on hot pickups can reach a volt peak, so give me a gain knob and something that survives a line-level source plugged in by mistake.

**Out:** about 1 V RMS flat out on a second 6.35 mm jack, happy into a guitar amp or a mixer, with a level knob.

The DAC only comes out on A0, and it has quirks. It needs up to 30 µs to settle, so I'll run at 32,000 samples a second, not 40,000. It can't reach either rail, it hates being loaded, and its output moves with the 5 V supply. I only care up to 6 kHz, but anything above 26 kHz folds back into that, so knock it down by 40 dB on the way in. Smooth the steps on the way out too.

**Footswitch:** one stomp for bypass, with a lamp. With the Arduino unplugged or my code crashed, bypass must still pass the guitar to the amp. No loud pop when it switches, please.

**The part I'm worried about is noise.** Everything runs from the Arduino's 5 V pin, which is nearer 4.7 V on USB and carries whatever the processor and my laptop put on it. With the strings muted I want to hear my pickups, not a whine. Aim for noise 65 dB below full output.

I stack a little display shield on top, so pass all the headers through and keep anything tall out from under it. The jacks and the stomp switch are too tall to go there, so they can hang over an edge or sit on short leads. Mono only. No battery, no phantom power, no headphone output.
