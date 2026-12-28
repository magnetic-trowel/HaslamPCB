# Old PC power supplies as safe bench outlets

Our school was given thirty PC power supplies, and I would like every electronics bench to have one. The trouble is what they can deliver. A supply that calmly puts 20 A into a slipped screwdriver is not something I can hand to a fourteen-year-old.

I'm after a board that plugs onto the supply's 24-pin motherboard connector and offers these on 4 mm binding posts:

| Post | Should deliver | Cut off by |
|---|---|---|
| +3.3 V, +5 V, +12 V | 5 A each | 7 A |
| -12 V | 0.3 A | 0.5 A |
| Common | the return for all of them | |

Each supply post needs its own protection and its own light. If one is overloaded, the others carry on, and the pupil can see which one tripped. It should stay off until somebody presses reset, because a post that keeps retrying into a short teaches the wrong lesson. Connecting a project with 1000 µF across its input is normal here and must not count as a fault. At 5 A I don't want to lose more than 0.1 V between the plug and the post, which matters most at 3.3 V.

The likeliest accident after a plain short is a lead from +12 V touching the +3.3 V or +5 V post. That should trip something, not push the lower rail up and wreck whatever is on it.

One push button turns the supply on and off. The supply's 5 V standby output runs that button and a USB-A socket, 0.5 A at most, which stays live for charging while the posts are off. After a power cut the posts must come back off.

Some of the older supplies won't regulate without about 10 W drawn from 5 V. Please include that load, with a way to leave it out for supplies that don't need it. It will be hot all lesson, so nothing a finger can reach should pass 60 °C.

Some newer supplies have no -12 V; a dark light is fine there.

Through-hole parts are welcome but not required. I'd prefer no firmware. The plug goes in at the back; the front edge is yours to arrange.
