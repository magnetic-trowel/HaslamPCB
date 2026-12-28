# Spark-free lead for bench gear on drill batteries

On site I power a small bench converter from cordless drill batteries. It has about 2200 µF across its input, and every time I plug in there's a crack, a bit more of the connector burns away, and the battery's protection trips. A pack like mine gives up at around 9.5 A, and a man with a similar converter measured a 76 A peak. An inrush thermistor cured his, but ran too hot near 10 A.

I want a small board in the lead that fills those capacitors gently and then gets out of the way. XT60 plugs, battery at one end, converter at the other.

**The job**

- 6 to 30 V, up to 10 A for hours on end.
- No more than 3 A drawn from the battery while it's starting, and fully on within a second.
- No more than 1 W lost at 10 A, board copper included. It'll live in heat-shrink, in a van that reaches 40 °C.

**What will catch you out**

Filling 2200 µF to 30 V puts about a joule into whatever does the limiting, and the transistors that are best at carrying 10 A are often poor at that. The converter doesn't wait politely either. It wakes up at a few volts and wants a couple of hundred milliamps while its supply is still climbing. If the board can't push past that, it'll sit there half on and cook.

I'm also not gentle. The plug bounces going in, and I swap packs in a second or two, when the converter's capacitors are still partly charged. The second connection has to be as soft as the first, even though the board has just been on.

If the output is shorted at plug-in, it should give up without damage. A pack wired backwards shouldn't kill it or the converter, and nor should pulling the plug at full load.

The converter's negative often ends up joined to other gear on the bench, so the negative has to run straight through unbroken.

About 25 x 60 mm, two layers, one light to say it's on. No microcontroller, no buttons.
