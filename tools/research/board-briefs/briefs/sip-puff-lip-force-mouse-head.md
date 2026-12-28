# Mouth-operated mouse: electronics for behind the mouthpiece

My brother has no use of his hands. He drives a computer with a stick held between his lips, and clicks by sipping or puffing. His works, but the cursor creeps. He can't let go and nudge it back to centre, so by evening he is fighting it, or waiting for someone to come home.

I'm a mechanical engineer and I'm building a better one. The housing, the stick and its flexure are mine. I need the small board that sits directly behind them.

**The stick.** It pivots on a flexure and the back end moves about 1 mm for a 2 N push at the lips. I need both axes, from 0.1 N up to 2 N in any direction. That means the smallest useful push is only 0.05 mm at the board. I can fix a magnet or any other small target to the end of the stick; the sensing method is your decision. Two things have already caught me out on a trial board. Tightening the mounting screws bent the board enough to shift the centre. And with a magnet, simply turning his chair in the room moved the reading a little, as did a phone on the tray. From 15 to 35 °C and over an eight-hour day, I want the resting point to stay within 0.03 N, or an honest explanation of what firmware has to do about the rest. It mustn't quietly learn a slow, deliberate push as the new centre.

**The breath.** A thin silicone tube, 2 mm bore, brings mouth pressure to the board through a replaceable filter. The range is 5 kPa either side of room pressure, and he should be able to tell a soft puff of 0.5 kPa from a hard one. Weather, a slammed door and a ride in a lift must not click. What comes down that tube is warm and wet, filter or not. Some of it will condense, so choose a sensor that tolerates it.

**The computer end.** One USB-C cable, up to 2 m, to the PC, where it appears as an ordinary mouse. From lip movement to report should be under 20 ms. When the PC sleeps, a hard puff should wake it, so the breath sensing has to stay alive within the 2.5 mA that USB allows a sleeping device. I'd like to write the firmware in Arduino, on any microcontroller with native USB, and to update it without opening the housing.

There is also a 3.5 mm jack for one ordinary ability switch on 2 m of wire.

**Living with it.** The housing is a slim tube so that it doesn't block the screen. The board is a disc of no more than 42 mm diameter, held by three screws, with the stick on its centre line. The USB and switch sockets face backwards, away from his face, and so does the one status light. Total draw should stay under 0.3 W, because this is centimetres from his mouth and shouldn't feel warm.

He sits on a synthetic cushion and picks up a good static charge. A spark to the mouthpiece or either socket mustn't damage anything or leave the mouse frozen. The laptop is often on a two-pin charger, whose leakage tingles on bare metal. Nothing connected to USB ground may have a way to his lips, including through a wet tube.

Bluetooth, a display and gamepad modes can wait.
