# First power-up guard for new boards

Every board I build gets one moment of terror, when the supply goes on for the first time. My bench supply has a current limit, but it also has a big capacitor across its output. With a solder bridge on the board, that capacitor empties into the fault long before the limit wakes up.

I want a palm-sized gadget that goes between any supply and the new board and lets through only what I've dialled in.

**In and out.** Input is 3 to 20 V from a bench supply, a wall adapter or a battery pack, on screw terminals or banana leads. The output goes to the board under test the same way. It should run from the input itself, with no battery of its own. I will swap the input leads one day, and that must not hurt the gadget or the board.

**The knob.** One knob sets the limit from 20 mA to 1 A. The low end is where I'll use it most, so 20, 50 and 100 mA should be easy to set apart, not squeezed into the first sliver of the turn. Within 10% above 100 mA and within 5 mA below that is good enough. At 1 A I can give up 0.4 V between input and output, no more, because 3.3 V boards have to start properly.

**Two modes, on a switch.**

- *Hold*: the current stays at the limit for as long as I like, so I can hunt for the warm part.
- *Trip*: if the board is still at the limit after about 50 ms, the output goes off and stays off until I press a button. The delay is there because a healthy board has to charge its own capacitors. It must still be limiting during those 50 ms.

An LED for "limiting" and another for "tripped" would be enough display.

**The first microseconds.** This is what the gadget is for. When the output is shorted, whatever is stored on the output side goes straight into the fault, so I'd like no more than about 1 µF there. The limiter also has to catch a hard short quickly: back within twice the set current in 10 µs or so. It still has to be steady with anything from a bare resistor to 1000 µF on the output, without ringing or buzzing around the limit.

**Heat.** A short at 20 V and 1 A is 20 W in something the size of a matchbox. It has to survive that for the 50 ms in trip mode, including when I press the button again straight away, several times. In hold mode I expect it to carry on indefinitely while it is burning 2 W or less, which covers 100 mA from 20 V. Above that it may hold for as long as it safely can and then trip by itself. A small clip-on heatsink is fine.

**One catch.** The board under test is usually also plugged into my laptop for programming, and often has a scope clipped to it. Its ground is therefore already joined to the supply's ground by another route, and the limit must still work.

I'd like it no bigger than 60 x 40 mm, two layers, with parts I can replace by hand. I don't mind whether there is a microcontroller in it, but the limiting itself shouldn't depend on code.
