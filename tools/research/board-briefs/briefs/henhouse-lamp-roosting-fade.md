# Henhouse lamp that dims slowly enough to roost

My aunt keeps thirty hens in a shed with no mains. In winter she hangs up a battery lamp so they get a longer day and keep laying. When she switches it off, every bird still on the floor is suddenly blind and stays there all night in the cold. I'm studying electronics and promised her a lamp controller that does dusk properly.

**What it should do**

In the morning it brings the light up over about ten minutes at a set time, then switches off once there is real daylight. In the afternoon it comes on as daylight fails, holds until a set bedtime, then fades to nothing over 30 minutes. The hens see it getting dark and climb onto the perch.

The end of that fade is the whole project. I tried a cheap dimmable driver, and it went smoothly down to a few percent and then snapped off, which is exactly what we are trying to avoid. I want the light to keep falling evenly to the eye until it is below a thousandth of full brightness, and only then go out. No visible steps, no shimmer, no flash when it starts from dark or the battery goes back on. I don't know how well hens see flicker, so please keep any ripple or pulsing in the light at 1 kHz or faster.

**Lamp and battery**

The lamp is one warm white LED, about 3 V at 1 A, on its own heatsink above the perches. It hangs on up to 4 m of ordinary two-core cable from the control box. The cable will get pecked, pulled out and shorted, and plugging it back in with the power on must not kill the LED.

Power is a 12 V, 18 Ah sealed lead-acid battery, which she swaps every Sunday for a charged one. It can be anywhere from 10.5 to 14.8 V. Four hours of full light a day should cost no more than about 1.3 Ah, so a week uses roughly half the battery. For the rest of the day the box should draw under 1 mA. She will connect the battery backwards one day. If it runs low in the evening, start the fade early instead of cutting out.

**Using it**

She needs to set the clock, the wake time and bedtime, and the maximum brightness, with gloves on and without a phone or laptop. A few buttons or knobs and a very simple display would do; you choose. The clock has to keep going while the battery is swapped and stay within a couple of minutes over a winter month.

The daylight sensor sits in the box behind a small window. It can probably see the lamp as well, so the lamp must not talk itself into switching off.

**Where it lives**

The box is screwed to the shed wall, -15 to 35 °C, with condensation, fine dust and ammonia from the litter. Anything left as bare copper goes green in there within a season. Battery and lamp wires go to screw terminals.

I can solder surface-mount parts down to about 0.5 mm pitch and I'll write the firmware, so any small microcontroller with free tools is fine. Two layers, please. No radio, no charger. How you do the last part of the fade is up to you.
