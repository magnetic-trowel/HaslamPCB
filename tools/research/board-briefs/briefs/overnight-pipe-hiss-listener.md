# Overnight listener for pressurised leaks behind drywall

You know how I keep getting asked to look at damp patches? Half the time the pipe is behind plasterboard, and I can't tell a leaking fitting from condensation without cutting a hole. Could you help me with a box I can leave against the wall overnight that tells me whether something in there is hissing?

Water squeezing out of a crack or loose fitting makes a steady broadband hiss, from several kHz up into ultrasound. It is faint, and the wall eats the top end first, so I don't want to bet on 40 kHz alone. Please make it usable from about 8 to 40 kHz and leave the exact band to firmware. Pumps, voices and doors come and go; a leak doesn't. So it should judge how long the hiss persists, over 20 minutes or more.

One catch: the leak is probably already running when I hang the box up. It can't just learn "normal" at switch-on and look for changes. It has to compare against a level it can trust, so its own noise must be low and the same every night. A button to store a reading from a known good wall would help.

I'm picturing one MEMS microphone with response into ultrasound, a lot of gain, and a microcontroller that takes spectra. An ST IMP23ABSU looks right, but another is fine if it reaches 40 kHz. Its own noise is only about 8 µV over the audio range, and a small leak may sit below that, dug out by averaging. I want the microphone to be the noisiest thing in the chain by a clear margin, right across the band.

That's the bit that worries me. My last attempt found a beautiful leak in every house, and it was the box's own voltage regulator. It got in through the supply, and I'm fairly sure through the air too, because the ceramic capacitors were singing into the microphone a few centimetres away. With the sound port blocked I'd like a flat, featureless floor, with no lines in the band from the regulator, the clocks, the LED or the processor waking and sleeping.

Power is 5 V on USB-C from whatever phone charger is lying around, so expect a rough supply with switching hash of 100 mV or so. No battery. Less than 200 mA all in, please. USB data would be handy for loading firmware and pulling off the night's log, a level and a verdict every minute for at least 12 hours, kept if somebody pulls the plug.

Outputs are a bright lamp I can see from the doorway and a relay contact on a two-way screw terminal for an alarm panel or dialler: 30 V, 1 A, dry, with up to 10 m of bell wire on it. If the relay or lamp being on changes what it hears, it mustn't talk itself into staying on.

The box is about 90 x 60 x 25 mm plastic and hangs flat against the wall, microphone facing it through a small hole with a foam ring. So the port needs to be on the wall side, away from edges and cables. The lamp and button face the room, and USB and the terminal come out of the bottom. Utility rooms, 5 to 35 °C, sometimes damp.

No Wi-Fi, no app. It should never store actual sound, only levels. Processor, supply scheme and filtering are up to you.
