# Silent supply for a synthesizer's glowing display

You asked what I'm doing with the old keyboard on my bench. It's a late-eighties synth, and like most of that age its display has gone dark. The LCD itself is fine. What died is the electroluminescent sheet behind it, a thin glowing foil that needs about 100 V AC. New sheet is easy to buy and cut to size. The trouble is the little inverter that feeds it: the original whines, and the cheap replacement I tried whines more, both into the room and out of the audio jacks.

So, could you do me a small board to replace it?

It gets 5 V from the instrument, where I can spare 300 mA. That same 5 V feeds the digital side, and the audio converters aren't far down the line from it. Out goes roughly 100 V rms at 400 Hz to the sheet, on two wires about 15 cm long that pass the output amplifier on the way. I'm not wedded to 400 Hz if you can argue for something better, but much faster wears the sheet out sooner.

The sheet is 120 x 50 mm. To the electronics it's a plain capacitor, something like 27 nF when new, taking 7 mA or so. Unfortunately it's also a loudspeaker. The two faces pull on each other with the voltage, so the foil flexes, and if the waveform has sharp corners you hear a buzz instead of next to nothing. The same corners jump across to any wiring nearby. I'm fairly sure a nice soft waveform is most of the cure. I don't need a laboratory sine wave.

The other half of the noise comes from making the high voltage in the first place. The replacement I bought idles in little bursts when the load is light, and the burst rate lands right in the middle of the keyboard's range. Whatever yours does internally, please keep it out of hearing at every brightness, and don't send it back up the 5 V.

My test will be simple. Lid closed, volume at maximum, no notes held, headphones on: I shouldn't be able to tell whether the backlight is on. With my ear half a metre from the display in a quiet room, I'd forgive a trace of hum from the foil itself, but nothing from the board.

These sheets fade over a few thousand hours, and their capacitance drops as they do. I'd like a trimmer to set the brightness, from about 60 to 110 V rms, so I can turn it up in a few years. The setting should stay put as the sheet's capacitance falls, rather than wandering off by itself. And if the sheet is unplugged or cracks, the output mustn't climb above 200 V peak, nor should a short do any damage.

It has to go where the old one sat: 45 x 30 mm, no more than 12 mm tall, with a mounting hole at each end. Metal chassis underneath, so mind what's on the bottom. Small plugs at both ends would be lovely, different ones so I can't mix them up. I work on this thing with the lid off, so a mark showing where the high voltage lives, please, and nothing left charged a second after switch-off.

How you make the voltage and shape the wave is entirely up to you. No microcontroller unless it truly earns its place.
