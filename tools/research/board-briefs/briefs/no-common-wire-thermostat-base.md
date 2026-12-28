# Thermostat wall base for houses with no common wire

In older houses nobody ever pulled a C wire, and the clever thermostats we fit there go flat in a month or steal so much power that the furnace board thinks it's getting a call at 2 a.m. I want a wall base that gets this right, with our own display head clipped on the front.

**Wires.** Screw terminals for solid 18 AWG: Rh, Rc, W, Y, G, one second-stage wire, and C for the houses that have it. It's all 24 VAC class 2, really 20 to 30 V. Some houses have one transformer, with Rh and Rc linked. Others have two, wired in either phase to each other. Heat runs off Rh, cooling and fan off Rc, and the second stage has to be settable to either. The worst case is a heat-only house with just two wires, R and W.

**Switching.** Four silent outputs, no relays. Each one carries anything from a 40 mA isolating relay up to 1 A steady, and 3 A for a tenth of a second when a contactor pulls in. The loads are all coils. A gas valve must never open or stay open because the micro crashed or ran out of power. Somebody will also short W to C at the furnace, and I'd like the base to survive that.

**Living off the line.**

- *Nothing calling:* all the current you take goes through the furnace's own input. Keep it to 0.5 mA average per wire. For some touchy newer boards even that is too much, so let me pick which wires it steals from, and use C alone when it's there.
- *Calling:* your switch is a dead short across the only two wires you've got, and the base still has to eat. However you take your share, the coil mustn't notice: no buzz, no dropout on a weak 20 V transformer, no voltage spikes.

The head needs 3.3 V at 1.5 mA on average, and 20 mA for up to 50 ms when its radio talks. The base itself has to get by on about 2 mW. At 20 V and 0.5 mA there are only about 14 mW to be had before losses. No battery to change. It should ride through a ten-second dropout, and after a long outage start from flat by itself, with nothing calling.

**Room temperature.** The sensor is on this board and should read the room within 0.5 °C after half an hour with cooling, fan and second stage all pulling 1 A. Keep the base's own heat in that state under about 0.4 W. The hole in the wall behind the plate blows attic air in January, which fools sensors too.

**The head** plugs onto a small header: 3.3 V, ground, a serial link and a wake line. It says what to call for; the base drops every call if the head goes quiet for a minute. The base reports temperature, whether each R is alive, and the stored reserve. A small micro on the base is fine.

**Fit.** Plastic wall plate, board no bigger than 100 x 75 mm, hole in the middle about 20 mm across for the cable, everything on the front under 10 mm tall. Homeowners will touch the pins behind the head. Rooms run 5 to 40 °C.

How you switch, harvest, store and isolate is up to you.
