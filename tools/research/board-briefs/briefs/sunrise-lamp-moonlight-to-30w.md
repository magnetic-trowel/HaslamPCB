# Sunrise lamp driver, from moonlight to 30 W

I'm building a bedside lamp that wakes me with light. Over the 30 minutes before the alarm it climbs from a glow I can only just see to a properly bright 30 W, starting on warm white alone and finishing with warm and cold both full. I've got the lamp, a big frosted plywood box. I need the board that sits in its base.

There are two LED panels, one warm and one cold. Each wants 0.83 A constant current at about 18 V, so 15 W apiece, on 30 cm leads. Everything runs from a 24 V, 2 A adapter.

My first attempt used an ordinary dimmable LED driver, and the start was awful. Nothing, nothing, then a jump to about one percent, which in a dark room is like somebody opening the door. This one should begin around a ten-thousandth of full brightness and climb with no step I can see and no flicker anywhere. It also mustn't flash when I plug it in or when the processor restarts.

The other complaint was noise. The lamp stands 40 cm from my pillow, and the old driver sang faintly while it dimmed. I want silence at every brightness.

The clock should drift less than a minute a month, and a power cut must not lose the time or the alarm. If the power returns halfway through a sunrise, pick up where it should be by then. If it's still off at alarm time, my phone can deal with it.

Controls are one knob with a push switch, plus a small I2C display on a 10 cm lead that goes completely dark at night. Any microcontroller I can program over USB is fine; no Wi-Fi needed.

The base is closed, with no fan and roughly 90 x 70 mm of floor, so the board can't waste more than about 4 W at full light.

How you cover such a wide range is up to you. That's the part I couldn't solve.
