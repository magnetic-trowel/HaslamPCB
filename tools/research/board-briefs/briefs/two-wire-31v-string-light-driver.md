# Smart driver for two-wire 31 V string lights

My flat inherited some Christmas lights with only two wires but two sets of LEDs. One set lights with the wires one way round, the other when swapped, and the button box alternates quickly so both look lit. I'd like my own ESP32 in charge instead.

I tried a motor driver module with the ESP32 swapping. Whenever Wi-Fi got busy, the lights twitched. So this board should do all the swapping itself. My controller only sends two 3.3 V PWM signals at about 1 kHz: brightness of set A and brightness of set B. They aren't synchronised to anything on your board, and I don't want them beating with your swapping into a slow shimmer. Fading should look smooth from about 2 % up.

If the controller hangs, the lights can stay as they are, but the board must never short its own supply. Unplugged, they go dark.

There are two strings showing the same thing, up to 0.4 A each. The original 31 V brick is only 12 W, so for both I'll buy a 31 V, 1 A one. Each string is 20 m of thin outdoor cable that squirrels chew; a shorted one shouldn't kill the board or darken the other string.

Please also give me 3.3 V at 500 mA for the ESP32. It all lives in a small closed plastic box. Ideally no programmable chip.
