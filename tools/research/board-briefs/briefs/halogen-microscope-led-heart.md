# LED heart for an old 6 V halogen microscope

Our school's teaching microscopes use 6 V, 20 W halogen bulbs. I'd like to convert them to a 3 W white LED without touching the mains side.

The transformer stays: 6 V AC at 50 Hz (really 5.4 to 7.2 V), and it feeds the bulb 3.3 A today. The old dimmer comes out and your board connects straight to that winding.

The LED needs up to 1 A at about 3 V. It sits on its own aluminium block where the filament was, on 10 cm leads. The knob has leads too.

Pupils film pond life with their phones, so the light must not pulse at all: no chopped dimming, and ripple below 1 % of the light at any setting. The knob should run smoothly from full down to 1 %, which is only 10 mA, without a jump or the lamp going out. The mains switch does off.

What worries me: rectified 6 V sags a long way between mains peaks at 1 A, and the LED still needs its 3 V.

The board has a 60 x 45 mm space, 30 mm high, in a vented cast-metal base it can be screwed to. The base must stay below 45 °C in a 25 °C room. A broken knob wire must not send the LED above 1 A, and unplugging the LED while it is on must do no harm.
