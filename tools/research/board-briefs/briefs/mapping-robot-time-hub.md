# One clock for every sensor on my mapping robot

My tracked robot maps orchards with two lidars, four cameras, an IMU and an RTK GNSS receiver, and they all disagree about what time it is. When it spins at 180 degrees a second, one millisecond of error smears a tree 20 m away by 6 cm.

I'd like a hub that owns the time. It locks its own oscillator to the GNSS pulse, tells every sensor the time, and sends the computer a time-stamped record of every event, plus the IMU and GNSS data.

What plugs in:

| What | Signals | Cable |
|---|---|---|
| GNSS receiver | 3.3 V pulse per second in, 3.3 V serial at 115200, takes 5 V from the hub | 1 m |
| 2 lidars | pulse out plus one-way serial time message, once a second | 2 m |
| 2 industrial cameras | 24 V trigger into an optocoupler (15 mA at most), open-collector "exposing" signal back | 5 m |
| 2 board cameras | 3.3 V trigger, 3.3 V "exposing" signal back, 24 V would kill them | 1 m |
| IMU | 3.3 V serial at 921600, data-ready pulse at 400 Hz, takes 5 V from the hub | 0.5 m |
| Robot computer | 100 Mbit Ethernet, and the hub should be a PTP master on it | 2 m |

The lidars are Ousters. Their pulse and serial inputs are optocouplers that want 3 to 5 mA at 3.3 V or more, and polarity is a setting, so I'd like to be able to flip it on my side too.

The cameras run at 20 frames a second and choose their own exposure times. I want the *middle* of all four exposures to line up, so the hub has to time both edges of each "exposing" signal and move each trigger to suit. At the hub's connectors, triggers meant to be simultaneous should agree within 1 µs, and events should be stamped within 1 µs of its clock. The industrial cameras' own optocouplers add 5 to 40 µs, which I'll calibrate out, but only if your side drives and loads them the same way every time.

Under trees or a bridge the GNSS drops out. After ten minutes locked, I'd like less than 10 µs of drift over a 100 second outage. That's 0.1 ppm, which sounds easy until the box warms in the sun or a power supply beside the oscillator changes load.

The other trap: the camera bodies are bolted to the frame, and so is the battery negative, via the motor controllers. When the tracks pull hard, the grounds move by a volt or so and trigger edges shift or double. That must not upset the timing or damage a port, whichever sensors happen to share a ground.

Power is the robot's 24 V lithium pack, 20 to 29.4 V, with spikes to 40 V when the tracks brake. GNSS and IMU together take up to 600 mA at 5 V. Lidars and cameras are powered elsewhere.

It lives in a sealed aluminium box, -10 to 50 °C outside, shaken constantly. Locking connectors please, all along the two long sides, and make it hard to plug a board camera into a 24 V port. An activity light per port would help in the field.

I write C for STM32, so stay there if it fits, with USB for flashing. The rest is yours to pick.
