# 16 A mains relay that doesn't arc and doesn't need a heatsink

The solid-state relay in my workshop test rack cooked itself, and the plain relay before it welded shut on a big toroidal transformer. I want a triac that makes and breaks the load while a power relay carries the current in between.

It switches one live conductor, 100 to 240 V, 50 or 60 Hz, 16 A continuous, behind a 16 A breaker. The rack gives it 12 V DC (100 mA to spare) and an on/off signal anywhere from 3 to 24 V. I touch both, so they need reinforced insulation from mains.

A jumper chooses the closing point: voltage zero for power supplies with big input capacitors, voltage peak for transformers. Aim within half a millisecond, and expect a 150 A first half-cycle when I get the jumper wrong. The relay takes around 10 ms to move, drifting with temperature and age.

The triac would make about 17 W at full load, so it may only conduct for a few cycles each way. I switch up to six times a minute. If the relay fails to close, shut off and light a fault LED; if it sticks closed, light it too.

Off, it should leak under 1 mA, and drills on the same circuit mustn't trigger it.

It must fit 100 x 60 mm, 40 mm tall, in a closed 50 °C rack. Screw terminals, neutral included.
