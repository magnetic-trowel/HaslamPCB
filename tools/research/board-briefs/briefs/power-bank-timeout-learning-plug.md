# Plug that learns how to keep a power bank awake

Around the plant I leave small data loggers on noisy pumps for a week or two, each running from a USB power bank. They draw about 10 mA at 5 V. The bank decides nothing is connected and switches off.

I want a pass-through, USB-A plug one end and USB-A socket the other, that draws a short pulse often enough to keep the bank on. Fixed ones exist, but banks disagree. Some give up after 5 seconds, others after 100; some notice a 0.15 s pulse, others want 3 s. Around 200 mA suits most. A setting that suits them all wastes more than my logger uses.

So it should learn. I press a button, it finds the longest gap and shortest pulse this bank accepts, keeps a safety margin, and remembers them. The snag: finding the limit means letting the bank switch off, which kills the plug's own supply too, and many banks then need their button pressed. I'll happily press it a few times if a light tells me when. In normal use it must never let the bank drop.

Between pulses it should take under 0.5 mA. The logger may draw up to 1 A at times, and shouldn't notice the pulses.

Keep it narrow enough not to block the bank's second socket. If the firmware hangs mid-pulse, nothing may get too hot to touch.
