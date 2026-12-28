# 24 V to 5 V feed node that clamps flat to an LED channel

Addressable 5 V LED strips on a shopfront need feeding every few metres or the far end goes pink. I run one 24 V cable along the wall and want a small converter at each feed point, tucked in the aluminium channel behind the strip. The ones I've bought work on the bench and cook once they're boxed in: nothing flat to press against metal.

So the back of this board has to be completely bare and flat: no parts, no solder lumps, no lead ends. It goes down on the channel with a 1 mm thermal pad and two M3 screws, then gets potted. All the heat leaves through that back face. Channel can be at 60 °C on a sunny wall, and the board has to run at full load there all day. The channel is usually earthed, so nothing on the back may be able to short to it if the pad gets nicked.

Output is 5 V at 8 A continuous, one strip segment per node, on a pair of wires no more than 30 cm long. I'd want 93 % efficiency or better, which is still 3 W to get rid of. The 24 V comes in on a short pigtail teed off the main cable, so only this node's 2 A or so passes through the board. Up to ten nodes share a cable. With drop it can be 20 V at the far end, 28 V near the supply. People do plug the long cable in live, and it rings well above the supply when they do.

Strips fail, usually water in a joint. A shorted segment must shut down its own node and stay off until the 24 V is cycled, with the other nodes unaffected. If the converter itself dies shorted, it must drop off the cable too, and it must not put 24 V on the strip.

Must fit a 30 mm wide channel, 70 mm long at most, parts no taller than 12 mm. Solder pads for wires. One LED to check before potting. No microcontroller, no data line. The converter and how you protect it are up to you.
