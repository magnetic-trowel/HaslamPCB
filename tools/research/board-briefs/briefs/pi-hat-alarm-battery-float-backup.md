# Pi backup HAT using an alarm-panel battery

You know those 12 V, 7 Ah sealed bricks in every burglar alarm? I want one to keep my Raspberry Pi 4 home server alive through power cuts, about five hours at its usual 8 W. The board sits on the Pi's header and an old 19 V, 65 W laptop brick feeds it.

With mains present, the brick runs the Pi and looks after the battery. When mains drops, the Pi mustn't notice. It can pull 3 A at 5.1 V for short bursts.

The battery will sit on float for years, in a cupboard between 5 and 40 °C. The maker says 13.5 to 13.8 V at 25 °C, less by 18 mV per degree warmer. Go by the battery's temperature, not the board's, which will be warmer. Refill at under 1 A; overnight is fine.

One GPIO says mains is out, another says shut down now. At 10.8 V disconnect completely, under 1 mA left. When mains returns the server must boot by itself, even if it had just shut down.

I will connect the battery backwards one day, probably with the brick plugged in. Nothing should die. It can also push nearly 200 A into a short, so mind the leads (50 cm, push-on tabs).

Leave room for the Pi's fan, and don't mind if somebody plugs in USB-C as well. It needn't earn the official HAT+ badge.
