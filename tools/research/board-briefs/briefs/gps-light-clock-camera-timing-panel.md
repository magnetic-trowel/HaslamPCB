# A clock made of light, for finding out when my camera really took the picture

When an asteroid passes in front of a star, the moment the star vanishes is worth timing to a few milliseconds. Analogue video could be stamped with GPS time field by field, but digital cameras have ended that. The capture program writes a time on each frame, but nobody can say whether it marks the start of the exposure, the end, or the moment Windows noticed. Many of our astronomy group's sensors also have rolling shutters, so top and bottom aren't exposed together.

I want a panel we can photograph with the camera under test. It shows GPS time as moving points of light, so one frame shows when the exposure began and how long it lasted. Each row has twenty LEDs, and exactly one of them is lit at any instant, stepping along and wrapping round:

| Row | Step | Wraps after |
|---|---|---|
| 1 | 1 µs | 20 µs |
| 2 | 10 µs | 200 µs |
| 3 | 100 µs | 2 ms |
| 4 | 1 ms | 20 ms |
| 5 | 10 ms | 200 ms |
| 6 | 100 ms | 2 s |

Rows 2, 3 and 4 appear a second time along the bottom edge, at least 90 mm below the originals. The difference gives the rolling-shutter delay. A block of separate LEDs shows the UTC second of the day in some binary form. A frame that straddles the change of second mustn't be readable as a third, wrong time.

The light is the measurement. Each LED must be fully on, or fully off, within 200 ns of its proper moment across the whole panel. This means the light itself; some LEDs glow on after the current stops. No multiplexing or PWM dimming that a 20 µs exposure could catch. An LED lit for 1 µs has to show up in the same picture as one lit for 10 ms, so let me set each row's current separately, over about 100 to 1. Rows 1 and 2 only need the top 10 to 1 of that; the others may be slower at the dimmest settings, up to 2 % of their step. One colour throughout, between green and red.

When locked, the steps should be within 1 µs of UTC. If reception drops, it can coast for one minute while staying within 10 µs. After that, or before the first proper fix, the panel has to look obviously wrong in a photograph. A receiver just switched on may be whole seconds out until it has learned the current leap-second count.

The antenna is an ordinary active one on a 3 m cable with an SMA plug. My worry is the oscillator: it shares the board with some 200 LEDs, and I don't want the clock pulled along by the display it drives.

Power is a USB battery through USB-C, 5 V only, under 500 mA. It should last a six-hour night on 10 Ah, and dim settings mustn't let the battery decide that nothing is connected.

The panel is 160 x 120 mm, with only the LEDs on its matt black face. Everything else goes on the back or the lower edge. It needs corner holes for a bracket and will be used outdoors from -10 to 30 °C, often dewy.

Processor, logic and LED drive are your decision.
