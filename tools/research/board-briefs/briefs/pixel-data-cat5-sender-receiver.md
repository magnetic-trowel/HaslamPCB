# Addressable-LED data over 50 m of CAT5, one small board for both ends

Each winter my class designs a light show for the school roofline. The controller sits in a dry classroom and the first LED is up to 50 m away. People get flicker with only two metres of ordinary data wire, so running it straight there is hopeless. I want a thumb-sized board we can build in quantity and use in pairs: set one way it sends, set the other way it receives. Pupils will fit them, so the setting should be obvious to the eye and hard to knock.

**Sending end**

It takes two independent data lines from a controller with 3.3 V or 5 V logic, less than 30 cm away, and 5 V from the controller's supply. Both lines go down one CAT5 cable on an RJ45, so we can use ready-made patch leads. I can spare about 150 mA.

**Receiving end**

It sits within a metre of the first pixel of each strip and gives two clean 5 V data outputs. It gets its power from the strip supply, which is 5 V for some strips and 12 V for others, so say 4.5 to 13 V. The data must be 5 V in both cases, or as close as a sagging 5 V supply allows.

**What the signal has to survive**

The pixels are the WS2812B type. Data runs one way at 800 kbit/s, and a bit is a one or a zero depending on how long the pulse stays high: 0.4 or 0.8 microseconds, give or take 0.15. The controller already uses up some of that tolerance, so I'd like every pulse to come out of the far board within 50 ns of the length it went in. The cable's delay, about a quarter of a microsecond, doesn't matter at all. What matters is that rising and falling edges are treated alike.

The two ends have separate power supplies, on different sockets and perhaps different circuits. Assume their grounds sit a few volts apart, with mains hum on top. The cable needs some sort of ground reference, but if a strip's thick negative wire comes loose, I don't want several amps of LED current coming home through a CAT5 wire. Whether that calls for isolation or something simpler is for you to judge. Cost matters, as we'll build twenty.

**When things go wrong**

- Cable unplugged, or sender switched off: the outputs rest low and the strip holds its last picture. No random flashes. Many receivers do the opposite on an open line.
- A board set the wrong way round: two senders facing each other, or a receiver wired to the controller. It will happen. Neither the boards nor a 3.3 V controller should be harmed.
- Static when a pupil touches the plug, 8 kV contact. The cable runs outdoors along a gutter, so expect some surge from distant storms too.

**Shape**

About 20 x 50 mm, RJ45 at one end and screw or lever terminals for power and data at the other. The receiving board will be in a small vented plastic box outdoors, from -15 to 45 °C, and we'll coat it. A power light and one that shows data moving would save a lot of ladder work.

Two layers, ordinary parts, no microcontroller and no firmware. LED power doesn't pass through this board.
