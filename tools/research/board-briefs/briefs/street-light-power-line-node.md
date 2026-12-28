# Lamp post controller that talks over the supply cable

The radio controllers we tried in our town's street lights went deaf inside the steel posts. There are 300 posts on old underground cable, and I want the new ones to use the 230 V cable they are already wired to.

One board goes behind the door of each post. It has to:

- exchange a couple of hundred bytes an hour with the cabinet, and pass messages on for posts further down, over the live cable between 35 and 91 kHz, within EN 50065-1 limits;
- switch the lamp, an LED driver of up to 250 W that can grab 100 A for 300 µs at turn-on;
- dim it over 0-10 V, on wires my colleagues will treat as safe to touch;
- report whether the lamp is really drawing current, and which of the three phases the post is on, because nobody wrote it down.

If the cabinet goes quiet, the lamp must come on at night by itself or simply stay on.

The cable is a miserable thing to talk into. With lamps hanging on it, it can look like 2 ohms, and I still want 1 V rms of signal there, which with a multi-carrier signal means peaks around 1.5 A. When listening, the same two wires may carry only tens of microvolts of signal beside 230 V of mains. The lamp's own driver is a few centimetres away, makes noise in exactly that band, and its input capacitors soak up the signal. The board's own power supply must not add to the noise, and has to cover the transmit bursts.

The previous boards died two ways. Lightning on the network took out the transmitter, so plan for 6 kV surges, 3 kA. Others cooked: a long message puts a few watts into the line driver, in a sealed plastic box that sees -25 to 60 °C and heavy condensation.

The box takes a board of 150 x 55 mm with 35 mm of height, mains (with earth) and lamp terminals at the bottom, dimming at the top. Modulation is up to you. I will need about 330 boards, so choose a modem that can be bought in that quantity.
