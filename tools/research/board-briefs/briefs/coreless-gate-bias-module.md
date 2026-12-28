# Gate-drive bias supply with a transformer made only of board copper

The 1.2 kV silicon carbide half bridges on our lab bench run from an 800 V bus, and the switch node slews at up to 100 V/ns. Each gate driver needs a floating supply. The chip-scale isolated converters we have tried stop near half a watt, and conventional wound modules put too many picofarads between the switch node and our control electronics.

I want a small plug-in module whose transformer is spiral windings etched in the board, with no ferrite at all. One module per switch, two side by side on each half bridge.

What it has to do:

- Input 12 V, 10.8 to 13.2 V.
- Output +18 V and -4 V about a common source terminal, 2 W continuous in total. That covers gates of about 300 nC at 300 kHz. The charge pulses come from capacitors at the driver, so the module supplies the average, near 90 mA.
- Both rails inside 5 % from a tenth of full load to full load. With the driver idle, the positive rail must never exceed 20 V nor the negative one go beyond -5 V, because the gate oxide will not forgive it.
- Capacitance across the barrier of 3 pF as the goal and 5 pF as the most I would accept, counting everything that crosses it and not only the windings.

The arithmetic behind the last figure is short: 3 pF at 100 V/ns is 0.3 A, on every edge, straight into the primary ground. The converter must keep running normally through this, with no missed cycles and no output glitch above half a volt.

Isolation is for 800 V DC working with 1.2 kV peaks, tested at 3 kV RMS for one minute. Basic insulation is enough; our control side is isolated again further up. Treat the board as pollution degree 2, and consider the path through the laminate as well as along its surface. Tell me which creepage table you used.

The conflict is this. Windings facing each other closely couple well and make a good capacitor. Pull them apart and the capacitance falls, but so does coupling, and with no core the magnetising current is large whether or not there is load. The field also goes wherever it likes. There will be an earthed aluminium baseplate 12 mm below the module and another module's winding perhaps 15 mm to one side, and neither should pull it out of tune or overheat it.

I expect efficiency around 65 % at full load, and would rather have a predictable 60 % than a fragile 75 %. It must run at full output in 60 °C still air. The outline should stay within 25 x 45 mm, 8 mm tall, with primary connections on one short end and secondary on the other. Pins or castellated edges are both fine.

Frequency, topology, winding shape, layer count, board thickness and the way you regulate are all open, including whether anything needs to be sent back across the barrier. I do need to see how you estimated coupling, winding resistance and capacitance, and a way to trim the tuning on the first boards. A short on the output must not destroy the module. Formal emissions approval is out of scope, but the module must not upset the 5 V logic of the gate driver next to it.
