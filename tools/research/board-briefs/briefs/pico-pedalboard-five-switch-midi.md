# USB pedalboard for five footswitches and two expression pedals

Remember the pedal thing I said I'd build for your laptop rig? Here's what I have in mind.

It's a long aluminium box. Five footswitches along the front, each with a lit ring, two jacks on the back for expression pedals, and a USB lead to the laptop. The laptop sees a MIDI controller. No batteries, no wall wart, no audio going through it. A Raspberry Pi Pico does the thinking, and I'll write the code.

**The shape.** One board fills the box: up to 360 x 60 mm, with 35 mm of height inside. The switches need to be 75 mm apart, or you'll hit two with one boot. They're the soft-touch momentary kind with a threaded bush, so they clamp to the lid and their legs drop into the board. The jacks clamp to the back wall. So the box takes the stamping, but the board is held by seven parts at once, and I'd hate for the solder joints to end up carrying the load when the lid flexes.

**The Pico** goes in sockets so I can swap it when I kill one. Its own USB socket is too fragile to face a stage, so a short panel-mount lead runs from it to the back wall. Leave space for the plug and the bend, and let me reach the BOOTSEL button with the lid off.

**The lights.** Ordinary single-colour LED rings, 5 V, about 15 mA each. I want to dim each one separately: faint for "available", bright for "on". Everything together should stay under 250 mA from the USB port.

**The pedals** are the bit that needs care. An expression pedal is just a potentiometer, usually 10k to 50k, on a stereo quarter-inch plug. We feed it a voltage and read the slider. Three things go wrong:

- Makers don't agree on which contact is the slider and which is the supply. Yours and mine are different, and both should work in either jack. A small switch or a setting in the code is fine.
- Pushing a stereo plug in briefly connects contacts that shouldn't meet. A mono plug shorts one of them to ground for as long as it's in there. If the pedal supply is simply the Pico's 3.3 V, that's the whole pedalboard rebooting mid-song.
- Someone will plug in a guitar, or a synth output swinging ±10 V. Nothing should die.

So any plug, in or out, at any moment, with the power on: the switches keep working, the USB stays connected and the other pedal doesn't twitch.

For readings, 128 clean steps from heel to toe is all MIDI needs, but a pedal at rest must sit dead still. The Pico measures against its own 3.3 V rail, and that rail moves around a bit as the chip and the lights do their thing. With nothing plugged in, the reading should go to one end and stay there rather than wander.

A tap on a switch should reach the laptop within 5 ms, and one stomp must never count twice.

It lives on beer-sticky floors, so static from shoes on carpet is a given. Two layers, nothing exotic, and please print the names of things on the board.
