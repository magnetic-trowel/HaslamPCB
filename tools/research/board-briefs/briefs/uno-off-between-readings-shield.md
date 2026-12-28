# Shield that turns its own Arduino off between readings

Three soil moisture probes, read every ten minutes, saved to a card: the garden logger our class built works beautifully for two days, and then its four AA cells are flat. An Uno R3 draws about 50 mA even when the sketch does nothing, because the regulator, USB chip and power light never sleep. We'd rather not change boards, since everyone in the class already has an Uno and knows it.

So the idea is a shield that owns the batteries. It wakes every ten minutes, gives the Uno power, lets it take its readings for about five seconds, and then takes the power away completely. We want 100 days from one set of alkaline AAs.

**What's on it**

- Connector for a holder with four alkaline AA cells. The holder sits beside the Uno in the box.
- A clock that knows the date, wakes the Uno, and keeps time while someone swaps the cells.
- A microSD socket. The Uno is a 5 V board and the card isn't, and a card can want 150 mA for a moment when it writes.
- Screw terminals for three probes: 5 V, ground, and a 0 to 3 V signal to an analogue input. Together they take 10 mA, and only while the Uno is on.
- A way for the sketch to read the battery voltage, so we get a warning before it dies.

**The awkward bits**

Four fresh cells give about 6.4 V, which is too much for the Uno's 5 V pin and too little for its power jack. Nearly empty, they're around 4 V. The Uno should see a proper 5 V the whole way.

The sketch says "I'm finished" on a pin. For the first second or two after power-up the bootloader is running and that pin just floats, and that must not count as finished. If the sketch crashes, the shield should cut the power after a minute anyway and try again next time.

While the Uno is off, the whole shield should take less than 20 µA from the cells. Our breadboard version didn't manage it. The clock was still powered, and current sneaked through its signal wires into the dead Uno, enough to make the power light glow faintly. The card must not do this either.

We upload sketches over USB with the batteries still connected. That must never push current into the cells, and the Uno should stay on for as long as the cable is in. If the cable goes in halfway through a reading, it's fine for both supplies to be on until that reading ends.

**Shape**

Normal Uno R3 shield outline and headers. The USB socket and power jack underneath need to stay clear, and the card has to come out without taking the shield off. A button to force a reading would be nice, for showing people. It lives in a plastic box outdoors from spring to autumn, 0 to 40 °C.

We'll solder the headers and terminals ourselves and have the small parts fitted. Two layers please. Which clock chip and how the power is made and switched are up to you, but Arduino libraries should exist for anything the sketch talks to.
