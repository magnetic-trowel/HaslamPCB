# Four resettable breakers for the robotics bench

Every week one of my students pinches a wire, the blade fuse goes, and the whole robot dies with it. Nobody learns which harness was at fault.

I want a bench board that takes one 12 to 24 V supply, up to 20 A, and splits it four ways. Each output gets a knob that sets its trip current from 1 to 5 A, a reset button and a red "tripped" light. A tripped output stays off until somebody presses its button. If the short remains, it should simply trip again.

The other three outputs must carry on as if nothing happened. Our last attempt got this wrong: a dead short on one harness pulled the shared input down for a moment and the neighbouring controllers rebooted. The supply sits at the end of a metre of cable. Allow the neighbours a dip of 10 % at most.

Loads are brushed motors and motor controllers with up to 470 µF across their inputs. Plugging one in, or starting a motor for 20 ms at twice the knob setting, should not count as a fault. Motors also kick back when they are cut off.

All four outputs may run at 5 A for a whole lesson, and there is no fan. Knobs, lights and buttons go along the front edge, each beside its own output terminal. Knobs accurate to 15 %. No microcontroller.
