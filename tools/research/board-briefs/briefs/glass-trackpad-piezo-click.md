# Glass trackpad that clicks without moving

A hinged laptop trackpad only clicks at the bottom, and it rocks once the case has worn. In the older machines I rebuild, customers complain about it more than anything else. I want a replacement that is one flat piece of glass, feels how hard you press, and gives a kick you would swear was a button, wherever your finger is.

The circuit board is the pad itself. Its top face carries the touch grid and is glued under 0.7 mm glass, active area 120 x 75 mm on a board no bigger than 126 x 82 mm. All the parts go underneath. From the top of the glass to the lowest part I have 3 mm. With the glass, 0.1 mm of glue and a 0.8 mm board, nothing underneath can stand taller than about 1.2 mm, coils and connectors included.

It sits at its four corners on a thin steel frame that I make. Each corner of the frame has a 350 ohm strain gauge bridge bonded to it, four wires each, soldered to pads at that corner of the board. A 1 kg press on one corner gives about 1 mV for every volt you feed the bridge. I want to resolve 5 g, which is around 16 microvolts on a 3.3 V bridge, and a fresh reading at least every millisecond.

The kick comes from two piezo strips, 0.5 mm thick, glued to the underside left and right of centre. Each is about 40 nF and wants up to 200 V peak to peak, in one short cycle at 150 to 250 Hz. The shape and strength of the pulse should be adjustable. From the press crossing the threshold to the glass starting to move should take no more than 10 ms. The default threshold is about 150 g, with a lighter one for release, and somebody who types fast can make ten clicks a second.

The laptop side is one flat flex cable on the long rear edge: USB 2.0 full speed and 5 V, no more than 500 mA even in the middle of a click. It should show up as an ordinary precision touchpad with no driver to install, follow five fingers at 100 reports a second, and place a fingertip within half a millimetre. When the laptop sleeps it must drop to under 2.5 mA and still wake at a touch. I need some way to load firmware with the pad already glued up, so not on the glass side.

The trouble is that everything happens in the same instant. The high voltage fires exactly when the force and the finger position matter most, and it is only millimetres from a grid that is looking for changes well under a picofarad and from gauge wires carrying microvolts. My first attempt with off-the-shelf modules saw its own kick as a second press and double-clicked, and the pointer hopped a couple of millimetres each time. The pointer has to stay put through a click, and one press is one click.

Palms are damp and laptops get coffee on them, so treat the piezo voltage as something that could reach a person or creep across a dirty board edge.

The touch chip, grid pattern, processor, gauge amplifier and how you make the high voltage are up to you. Please use parts that can be bought in small lots: I expect to build fifty.
