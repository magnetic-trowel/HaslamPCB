# Replacement power supply for a clinic's salt-water chlorine maker

Our rural clinic makes its own disinfectant by passing current through salty water, which gives a weak hypochlorite solution of about half a percent. The cell is still good. The box that powered it died, the maker no longer sells it, and its replacement was a bare bench supply that corroded in one rainy season. I'd like a board I can build two or three of and forget about.

The cell is a single undivided one with coated titanium plates, on 1 m leads. It wants a steady current that I can set from 5 to 30 A, within 3 %. At that current it sits between 4 and 7 V, depending on how salty and how warm the water is. At 30 A we should make about 24 g of chlorine an hour, enough for nearly five litres. A batch is two to four hours. If scale or a dropped screw bridges the plates the board should simply hold its current or shut down, not fail.

Scale builds up on the negative plate, so the current has to reverse now and then. Reversing too often strips the coating, so the interval must be adjustable, from 2 to 12 hours of running, and lockable to "never" for cells with only one coated plate. Please don't just flip it. When the current stops the cell still holds a couple of volts, like a poor battery, and will push current back through whatever connects to it. I want the current brought down, the cell given time to settle, then the current brought up the other way over several seconds.

Power is the clinic's 12 V lead-acid bank, which also runs the lights. It is 11 V on a bad evening and up to 14.8 V when the panels are charging, with spikes when the water pump cuts out. The cable to it is 2 m and somebody has connected it backwards before. Below about 11.3 V, held for a minute, the chlorine maker should give way to the lights. Every watt lost is light we don't have later, so I'm hoping for 90 % at 30 A and 5 V, from the board's battery terminals to its cell terminals, reversing stage included. At these voltages each milliohm in the path counts. When idle it should draw under 10 mA.

It also switches a 12 V circulation pump (2 A, brushed motor) and a 12 V vent fan (0.3 A).

Now the serious part. The cell gives off hydrogen, about 14 litres an hour at full current. The gas goes up a duct with the fan in it. These must stop the cell current by themselves, even if the processor has hung or was never programmed:

- the airflow switch in the duct opens (a spinning fan with a blocked duct doesn't count)
- the flow switch opens
- the brine float switch opens
- the cell outlet passes 45 °C, measured by a thermistor

All are on 3 m of thin cable, and a broken or unplugged wire must read as a fault. After a trip, somebody has to press a button before it starts again. The fan should run for a minute before the current starts and ten minutes after it stops, and if the electronics lose their mind I would rather it ran than not. Nothing on the board that can spark in normal use, please, so no relays or contactors carrying the cell current. The box hangs in the same shed.

For the user I need three buttons and a small character display showing current, cell voltage, amp-hours in this batch, and the reason for the last stop in plain words. No network, no phone app. Any common microcontroller will do as long as I can reflash it over USB.

The shed reaches 40 °C and the air is salty and chlorinated, so the box is sealed plastic with an aluminium back plate as the only way out for heat, and no fan inside. I will coat the board, but the heavy terminals and the sensor connectors can't be coated where they mate. Think about what salt film does across those, and across the interlock inputs in particular, because a leaky film must not look like a closed switch. Battery and cell cables are 10 mm² with ring lugs. Keep them on one side and the small wiring on the other. Around 160 x 120 mm fits the box.

How you build the current source and the reversing stage is your choice. I can hand-solder large parts, but fine-pitch repairs are beyond me here, so I'd take a sturdier common part over a cleverer one.
