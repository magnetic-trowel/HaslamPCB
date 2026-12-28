# ±80 V amplifier for driving piezos and MEMS from a function generator

Small piezo stacks, bimorphs and electrostatic MEMS mirrors need far more voltage than a function generator gives. Ours give up at 20 Vpp, and the rack amplifier that does the job is shared by four groups. I'd like a palm-size box we can build five of: signal in, ten times the signal out, runs from a 12 V plug-top adapter.

The input is a BNC from the generator, up to ±8 V, and shouldn't load it noticeably. The output is a BNC giving ±80 V, DC-coupled, gain of +10 good to about 1 %. A front-panel knob adds a DC offset anywhere in the output range, because mirrors usually want a bias with a small wiggle on top. A third BNC gives a hundredth of the real output voltage for an ordinary scope input, so people can see what the load actually gets. One side of every load is grounded, and input and output share that ground.

The loads are capacitors, more or less:

| Load | Capacitance | What we do with it |
|---|---|---|
| MEMS mirror and a metre of coax | 100 to 200 pF | full swing to 20 kHz, small wiggles to 200 kHz |
| Bimorph | about 10 nF | full swing to 5 kHz |
| Largest stack | 100 nF | full swing to 500 Hz |

That works out at about 25 mA peak for the last two. The amplifier has to behave with any of these *and with nothing plugged in*: no oscillation and no long ringing on a step. Nobody wants to turn a trimmer when they change the load. Some rounding of the edges into the larger loads is fine.

Noise is the reason I'm not buying one of the cheap modules. A MEMS mirror turns millivolts into visible jitter. With the input shorted I'd like less than 0.5 mV rms at the output over the band we use, and no switching spikes I can pick out on a scope at 1 mV per division with a mirror connected. That is a lot to ask, with a converter making the high-voltage rails a few centimetres from an input whose errors get multiplied by ten. The converter also sees very lumpy current when a big piezo is being swung, and the peaks must not clip because of it.

It has to run like that all day, bimorph at full swing and 5 kHz, in a closed box in a 35 °C lab. Please work out the heat for that case and don't be fooled by the load being a capacitor. I'd been looking at the OPA462 or something similar for the output, but I'm not attached to it.

Things people will do to it:

- Short the output, probably for minutes. It should limit, get warm if it must, and recover unaided.
- Unplug a charged piezo, or plug one in while running.
- Tap or heat a piezo, which makes it generate voltage of its own back into the output.
- Turn it on with a mirror attached, or trip over the adapter lead. The output must stay within a few volts of zero while the supplies come up and as they collapse. The mirror costs more than the amplifier.
- Plug in a reversed adapter, or a 19 V laptop brick. Neither should be the end of it.

There should be an output switch that brings the load back to about zero volts when it is turned off, and a red light that means "high voltage may be present". The light has to tell the truth about the inside of the box, whatever the switch says. Once the power is pulled, the high voltage should be gone in a couple of seconds, before anyone has the lid off.

The adapter is an ordinary 12 V, 1 A type on a 5.5 x 2.1 mm barrel jack, centre positive. Some of ours are noisy, and that should not appear on the output either.

It goes in a 100 x 70 x 35 mm aluminium case, which is earthed, so the board can be no more than 94 x 64 mm, with nothing taller than 22 mm. Signal connectors, knob, switch and light on one long side, power jack on the opposite one. If you want to use the case wall for heat, go ahead, as long as no high voltage can reach it.

How you make the high voltage, clean it up and tame the capacitive loads is yours to decide. No microcontroller, please, and no display.
