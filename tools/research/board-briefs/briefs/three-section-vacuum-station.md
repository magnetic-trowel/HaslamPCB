# Vacuum station controller that won't let me wreck the turbo pump

One wrong flick at midnight puts atmosphere into a very expensive turbo pump, and all that prevents it now is toggle switches and a checklist. The station is for making my own vacuum tubes. It has a roughing pump, the turbo and a port where the tube gets sealed on, with valves between them.

What has to plug in:

- six gauges, 0-10 V, each fed 24 V at up to 2 W from the board, 3 m cables
- eight solenoid valves, 24 V, about 0.4 A, all spring-closed
- two 24 V contactor coils for the pumps, 0.3 A
- RS-485 to the turbo's drive unit
- eight illuminated pushbuttons and a three-colour stack light, all 24 V lamps, and an emergency stop
- USB for logging

It all runs from one 24 V, 6 A supply.

The part I care about most is that these stay true even if the firmware has crashed:

1. Roughing, high-vacuum and vent valves on the port: never two open together.
2. The high-vacuum valve opens only when the port gauge is below a limit I can set.
3. If the pressure behind the turbo passes its own limit, the high-vacuum valve shuts and the turbo contactor drops.
4. After a power cut or emergency stop everything stays off until I press reset.

So the permission has to be real hardware, with the processor only asking. I'd also like it to tell me which rule refused, and whether a valve coil is open or shorted.

The gauge output is logarithmic, about 0.6 V per decade on my wide-range ones, so 50 mV of ground shift from the valves is a 20 % pressure error. The board should add no more than 10 mV. A couple of gauges also have their own supplies grounded elsewhere, up to a volt or two away. A dead gauge or a pulled plug falls to near 0 V, which looks like a superb vacuum. That must never count as permission.

It goes in a 19-inch rack box, terminals along the back edge, button and lamp wiring to the front. Processor, logic style and valve drivers are your call.
