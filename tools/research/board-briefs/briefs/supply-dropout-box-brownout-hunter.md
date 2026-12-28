# Dropout box: interrupt a product's supply a thousand times

**Need:** one of our products loses its settings after some power glitches in the field. I want to find the glitch length that does it. The box sits between a bench supply and the product and interrupts the power, over and over, while a script checks the product.

**Power path:** 5 to 30 V DC, up to 5 A continuous, under 100 mV lost across the box at full load. The box runs itself from the same input. Supply leads are about a metre each way. Someone will connect them backwards.

**Dropout:** 100 µs to 2 s, length within 1% or 5 µs, whichever is larger. Single shot, or repeated up to 10 per second with a count. Two kinds:

- *Cut*: the supply is disconnected and the product coasts on its own capacitors.
- *Short*: the supply is disconnected and the product's input is pulled down, as when something else on the same feed shorts. With 1000 µF in the product it should go from 30 V to below 1 V within 5 ms. The bench supply must never see the short.

**The catch:** 1000 µF at 30 V holds 0.45 J, and every *short* puts nearly all of that into the box. At ten a second that is 4.5 W, on top of a very hard pulse each time. Either it copes indefinitely or it refuses the rate; it must not die on dropout 800. When power returns, those empty capacitors take a big gulp. The switch has to survive that.

**Controls:** a knob, a small display and a fire button for use by hand. USB to a PC for scripts, which sweep the length and read back the count. A 3.3 V trigger output on BNC that marks when the power really went, not when the firmware asked. The product is often on a USB debugger to the same PC, so assume its ground and the box's are joined by another route.

**If the box crashes or resets:** output off, pull-down released.

**Mechanical:** bench box, 4 mm sockets, input at one end, output at the other. No fan. Controller, switch and pull-down method are open. Two layers preferred.
