# Box that turns the music down when somebody speaks

Our village hall plays background music at coffee mornings, and whoever has the microphone ends up shouting over it. For my electronics course project I'm building a box that fades the music when it hears speech and lets it creep back afterwards.

The music comes from a laptop or an old CD player, in stereo, at up to 2 V RMS. It goes through my box to one stereo input on the hall amplifier. The announcement mixer keeps its own path to the amplifier. I only tap its line output, where speech is about 100 mV RMS, and the tap mustn't load it or add hum. RCA sockets for everything, please. Power is a 12 V plug-in adapter, the cheap switching kind.

Three knobs:

- how far the music drops, from about 3 to 27 dB
- how long it takes to come back, 0.3 to 3 seconds
- how loud speech must be before the box reacts

The drop should happen quickly enough that the first word isn't lost, but without a click or thump. Left and right must stay within 1 dB of each other all the way down and back, or the music seems to slide across the room. With nobody speaking, the music should come out at the level it went in, and sound just as clean.

The part that worries me is false triggering. The microphone hears chairs, the tea urn, and the music itself from the loudspeakers, perhaps 10 to 20 mV at my tap. If the music can trigger its own fade, the box will pump up and down all afternoon. Pauses between words shouldn't make it pump either.

Many published designs use an LED shining on a photocell. They're smooth, but the cells contain cadmium and vary from one to the next, and I'd like to sell a few boxes to other halls in the EU. So I need another way.

No microcontroller, because I have to explain every part of it to an examiner. An LED that lights while the music is held down would help people set the knobs. Two layers, knobs along one edge and sockets along the opposite one.
