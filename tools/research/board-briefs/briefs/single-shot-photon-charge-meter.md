# Gated charge meter for one flash of light

We measure faint fluorescence from single laser shots. What I need from each shot is one number: how much light arrived during a 1 ms window. The old integrating photometer that did this has failed for good, and my stopgap, a transimpedance amplifier with a fast digitiser and a sum over the samples, is too noisy at the weak end. I want a small board that collects the charge itself, holds it, and converts it once.

A shot delivers between one and ten million photons. The detector is a Hamamatsu S1336-5BK silicon photodiode, about 65 pF, which turns roughly 65 % of them into electrons. So the whole answer is 0.1 to 1 pC. I'd like single-shot noise under 1 % of the weakest shot, about 1 fC or 6500 electrons, and linearity better than 1 % over the range. Leave headroom to 2 pC. No photomultiplier or avalanche diode: we can't have high voltage near the sample.

Everything I would normally ignore is as big as the signal. The integrator chip I first looked at quotes a few tenths of a picocoulomb of charge kicked in by its own switches, which is more than a weak shot. The photodiode may leak 30 pA with just 10 mV across it, or 30 fC per window. A fingerprint across the input can do worse, and a capacitor that remembers a bright shot adds a little of it to the next.

Each reading should therefore be a pair: the light window, and an equal dark window close to it in time, subtracted. That only helps if the unwanted charge is the same in both. Room light and afterglow also reach the diode between windows, and that charge must go somewhere other than into the next measurement.

How it is used:

- A BNC input takes a 5 V TTL trigger from the laser controller through 3 m of coax. The window opens within 5 µs of the rising edge, with a fixed delay. Its length is set in software from 0.2 to 5 ms, normally 1 ms.
- Up to 10 shots a second. Light, dark and difference go to a PC over USB for every shot.
- An analogue monitor output of the integrator, on a second BNC, for a scope. Looking at it must not change the reading.
- USB-C gives both power and data. The PC's 5 V is noisy, and its ground is shared with a laser supply that thumps on every shot, at just the moment we integrate. The trigger cable brings in that same ground. What to isolate is your decision.

I also want to check the calibration without any optics, by having the board push a known charge of around 1 pC into its own input. Repeatable to 1 % from month to month.

The photodiode is a TO-5 can, soldered at one end of the board looking up through a hole in the lid of a light-tight metal box, inner size 80 x 50 mm. Connectors go at the opposite end. Any indicator LED has to be off while a window is open. The lab is 20 to 25 °C, and humid in summer.

The switching scheme, integrating capacitor, amplifier, converter and microcontroller are up to you, and so is the order of the two windows. I'll solder the photodiode myself, so tell me if any area needs special cleaning or must stay uncoated.
