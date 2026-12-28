# Nano board for four latching garden valves on AA cells

Allotments have no mains, so our drip watering must run on batteries. I want a carrier that a 5 V Arduino Nano plugs into, working four latching valves for a six-month season on four alkaline AAs.

The valves have two wires. A pulse one way opens them, the other way shuts them. Each coil is about 3 ohms, rated 6 to 18 V, and needs at least 6 V across it for 30 ms. That's a few amps, on up to 5 m of thin cable. Tired AAs can't do that, so store it up slowly first. Keep the draw on the cells under 100 mA; half a minute's charging is fine.

Only one valve is ever open, for up to an hour, four valves twice a day. A Nano left powered drains the cells in weeks, even asleep, so the board has to switch it off and wake it on time. Under 50 µA between waterings.

My worry is a valve stuck open. If the cells go flat or get pulled out mid-watering, the board must shut the open valve with the Nano dead. If there isn't enough stored to close, it mustn't open. No twitch from any valve at power-up or while I'm loading a sketch.

Screw terminals for the valves, a manual button for each, and the Nano's USB reachable. It lives in a damp box.
