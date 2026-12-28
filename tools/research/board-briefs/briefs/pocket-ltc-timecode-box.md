# Tiny timecode box for cameras

Could you design me a timecode generator small enough to velcro onto a camera? We shoot with three cameras and a sound recorder, one box each.

You plug it into a master by cable, it copies the running timecode (SMPTE LTC, usual rates from 23.98 to 30), then you unplug it and it runs alone, feeding LTC into the camera's audio input. One 3.5 mm jack does both jobs. After 24 hours any two boxes must still agree within a frame, between 0 and 40 °C. At 30 fps that leaves each box under 0.2 ppm. The affordable oscillators I can find promise 0.5, so how would you close the gap?

Some cameras take line level, some only have a microphone input, so the output needs both, chosen from my phone. Mic inputs often put a few volts of DC on the jack for powering a microphone, and that mustn't upset it. The camera's other stereo channel often records a microphone through a split lead, so no timecode or radio buzz may leak into it.

Bluetooth LE for setup, one button, one RGB light. It runs from a 400 mAh lithium cell, and I'd like 50 hours. USB-C charges it while it runs, and time has to hold as the charger warms everything up.

The board must fit 34 x 46 mm, cell flat behind it, jack and USB on the same short edge.
