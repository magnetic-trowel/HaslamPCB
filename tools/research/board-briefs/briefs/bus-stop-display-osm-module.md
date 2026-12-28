# Next-stop display for city buses, computer soldered to the board

The next-stop screens we buy for our city buses have a plug-in computer card that vibrates loose. This board replaces them, with the computer soldered down, at a price that lets us put one in every vehicle. It shows the stop name, speaks it, and takes its data from the bus network.

The computer is an OSM Size-S module with an i.MX8M Mini on it, the 30 x 30 mm kind with 332 pads underneath. Our software already runs on that chip. It wants 5 V and can pull about 3.5 W. The price I have to hit only works with a four-layer board, and everything we use on the module has to get out on those four layers. Once the module is down nobody can see the joints or swap it cheaply, so I want test points for each supply and the Linux console, and a way to force the module into recovery.

What plugs in:

| Connection | What it is |
|---|---|
| Bus supply | 24 V, ground and ignition signal, locking connector |
| Network | 100 Mbit Ethernet on an M12 D-coded socket, up to 15 m of cable |
| Screen | 10.1 inch, 1280 x 800, four-lane MIPI DSI by flex cable, 3.3 V logic supply |
| Screen backlight | one LED string, 24 to 27 V at 400 mA |
| Speaker | 8 ohm, 5 W, on a 1 m lead |
| Service | USB for loading software, microSD for logs |

Bus power is rough. Normal is 16 to 32 V. When the engine cranks it sags to 10 V for a second or two, and the picture may dim but the computer must not restart. Somebody will connect it backwards sooner or later. Part of the fleet is old, with nothing taming the alternator, so if a battery lead comes off while charging the supply can jump to 200 V and take a third of a second to die away. It has to survive that and come back by itself. Reckon on 20 W in total with the backlight full and the speaker talking. With the ignition off, the computer gets 30 seconds to shut down tidily, then the box may draw no more than 1 mA from the bus battery.

The backlight has to hold steady brightness over the whole normal range, and dim to 2 % at night with no flicker people can see and no whine from the board. The announcement has to be clean too: no buzz from the backlight.

The board goes behind the screen in a flat, closed aluminium housing with no fan, in the sun, so allow 65 °C air around it. The pocket is 150 x 100 mm and gives 12 mm above the board, except along the bottom long edge, where the housing is 22 mm deep for the connectors. All cables come in there and the screen flex goes off the top. The housing can carry heat away if you give it somewhere to touch.

I'd like one side of parts if possible. The rest is up to you: how the surge is stopped, which converters, amplifier and Ethernet chip, and where the module sits. No radio, no touch screen.
