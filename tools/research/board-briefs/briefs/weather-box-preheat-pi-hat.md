# HAT that warms a frozen box before the Pi starts

I fit weather stations on hill farms. Each is a sealed, foam-lined plastic box with a Raspberry Pi 4 inside, running off a 12 V lead-acid battery and a solar panel. On a -30 °C morning the Pi either won't boot or corrupts something trying. It is only meant for 0 °C and up.

So I want a HAT that wakes first. It takes the battery, warms the box with a separate heater pad, and only gives the Pi its 5 V when the air reaches 5 °C. After that it uses just enough heat to stay above 5 °C and keep the air 5 °C clear of its dew point, so nothing condenses on the boards.

**Supply.** 11 to 14.8 V through a 5 A fuse. The Pi gets 5.1 V at 3 A through its header, and someone will plug in the USB-C lead as well while servicing it.

**Heater.** The pad is 20 W at 12 V, which makes it 30 W on a charging battery. Hold it to 20 W average. The worst mornings need about an hour and a half, some 30 Wh. Below 11.5 V the heating stops, and stays off until the battery has properly recovered. If two hours haven't done it, give up for six and try again.

**Low battery.** At 11.0 V ask the Pi to shut down, allow it a minute, then cut its 5 V. Waiting with everything off should take under 5 mA.

**What must not happen.** The foam that lets 20 W lift the box about 50 °C will also cook it in July. If the heater switch fails shorted, or the controller hangs, something separate has to cut the heat before the air passes 50 °C.

The sensor has to read the air, not the warm Pi underneath, so I'm happy with it on a short lead. Battery and heater go on screw terminals I can work with cold hands. Every part on the board has to start at -30 °C, capacitors included.

The Pi should be able to read temperature, humidity, battery voltage and heater state. Leave room for its cooler. Everything else is your call.
