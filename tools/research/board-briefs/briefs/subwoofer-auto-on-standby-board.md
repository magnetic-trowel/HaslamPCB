# Auto-on board for a subwoofer with a dead standby circuit

Could you design me a little board to save my subwoofer? The amplifier is fine. What died is the always-on bit that hears the bass and switches the main transformer.

Mains in (100 to 240 V, 50 or 60 Hz), switched mains out to the amp's transformer, and a tap on the line-level input. When it hears 3 mV rms or more between 20 and 150 Hz for a second or so, it turns the amp on. After roughly 15 minutes without bass it turns it off. While waiting it should draw under 0.5 W. A single click or thump shouldn't wake it.

The transformer is a 500 VA toroid, and it gulps current if switched on at a bad moment. The contacts mustn't weld.

My first attempt, on stripboard, never slept. Hum landed in the band it was listening to, and the relay letting go was enough to wake it again. It must still sleep with 1 mV of input hum. The input ground belongs to the amp and the rest of the hi-fi, so it needs safety isolation from the mains, and the board mustn't add audible hum.

It lives inside the sealed cabinet at up to 50 °C, shaken by the woofer, and should last ten years. Four screws, 100 x 60 mm or smaller, mains at one end and audio at the other.
