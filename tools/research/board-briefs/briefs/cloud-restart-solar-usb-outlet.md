# Solar USB outlet that notices when the sun comes back

Folding solar panels with a USB socket have an annoying habit. A cloud passes, the phone cuts its charging current to almost nothing, and when the sun returns it stays there. In one published test a phone was still drawing 0.08 A in full sun. One large maker simply tells owners to unplug the cable and plug it in again. I'd like a small board that does that replugging for them, once, at the right moment.

It sits in the fabric pocket behind a 10 W panel: about 18 V at its best point, 22 V open circuit, up to 25 V on a freezing morning. There is one USB-C socket, 5 V at up to 1.5 A, for ordinary phones and power banks. No battery, please, since these panels get left in hot cars.

When a phone asks for more than the sky can give, the panel must not collapse. Hold it somewhere near its best voltage and let the phone find out it can't have more. A fixed setting is good enough; I don't need clever tracking.

The replugging is the interesting part. Resetting the port whenever the output sags means the phone chimes over and over for as long as the cloud lasts. Waiting for the panel voltage to recover is no better, because an unloaded panel climbs back to nearly full voltage in quite feeble light. The board needs some honest way of knowing that real power is on offer while the phone is taking hardly any of it. I have no favourite method.

What the owner should see:

- After a cloud, one interruption within a minute or so of the sun being properly back, long enough that the phone takes it for an unplugged cable.
- Then it leaves the phone alone until the next cloud, and never interrupts twice within five minutes. A phone that still takes little is probably full.

A small microcontroller is fine, but its supply is the same panel. If a deep shadow takes everything down, the board should simply start cleanly when there is light enough to be useful, without flickering on and off at dawn.

The pocket has no airflow and can reach 60 °C. Keep the board under 60 x 30 mm and 8 mm thick, with the socket on a short edge and two solder pads for the panel lead. Assume the lead will be soldered backwards at least once.
