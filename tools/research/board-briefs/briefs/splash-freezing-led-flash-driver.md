# Driver board for a microsecond LED flash

Hi,

I photograph splashes, popping balloons and breaking glass in a dark room with the shutter held open, so the flash is the exposure. A speedlight is far too slow: at 2 µs a shard moving at 50 m/s smears by 0.1 mm, which I can live with. I'd like one board that drives all my LEDs.

## The light

Twelve CXA2530 white COB LEDs, in four sleds of three wired in series. Each sled sits on its own bracket and plugs into the board through about 15 cm of wire. I want roughly 20 A through every sled, with the pulse width set in steps from 1 to 10 µs. Current should reach 90 % within 300 ns, drop just as briskly, and sag no more than about 10 % over the longest pulse. All four sleds should fire within 100 ns of one another.

One warning. The LEDs are rated for 1.6 A continuous, so we are well off the datasheet. Extending its voltage curve in a straight line suggests something near 100 V per LED at 20 A, or 300 V per sled, but it could be a good deal less. Please make the charge voltage adjustable from 150 to 350 V, and give me a safe way to see each sled's current on a scope so I can creep up on it.

## Triggering

- A 5 V logic pulse from my sound and laser delay box, on BNC.
- A camera sync contact on a 3.5 mm jack, which just closes. It must never see more than 5 V or more than a few milliamps.

Light should follow the trigger by a fixed delay under 2 µs, with jitter under 50 ns. The camera costs more than everything else in the room, so I want real isolation between both trigger inputs and the flash circuit. Please also consider what the unit does to itself: four fast 20 A pulses must not retrigger it or upset its settings.

## Power and pace

It runs from a 12 V, 2 A adaptor. One shot a second at any width is the normal pace; I'd also like bursts of ten 2 µs shots at 20 per second. First charge can take 5 seconds.

## Things that could go badly

A switch that sticks on, or a controller that hangs mid-pulse, would empty the stored energy into three expensive LEDs and then keep feeding them from the charger. Something independent of the controller should cap the pulse at about 15 µs. If the main switch itself has failed, stop charging and limit what reaches the LEDs as far as is practical.

The wiring to the sleds is inductive, and switching 20 A off quickly will kick. Allow for that, and for me unplugging a sled at the wrong moment.

There will be up to 350 V in there. When I switch off, pull the plug or open the lid (there is a lid switch), every capacitor should fall below 50 V within 5 seconds. I want a lamp that shows charge is present even if the controller is dead.

## Yours to decide

Charger type, switches, controller, sled connectors and board shape are all open. A knob or two, a ready light and a test button will do. No wireless, no app. I'll make the case around the board, and I'm buying the LEDs myself.
