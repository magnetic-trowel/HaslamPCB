# Four-stake resistivity transmitter and receiver, 200 V floating output

Drive current into the ground through one pair of stakes, read the voltage that appears between a second pair, and the ratio says how well the soil between them conducts. Repeat a few hundred times and you have a picture of a leaking pond liner or a buried wall. Our hydrogeology and archaeology crews do this with open designs that stop working in dry ground. I want a single board that holds up there: it drives stakes A and B, measures stakes M and N, and streams the result to a field laptop.

**Transmitter.** Up to 200 V between A and B, 0.1 to 50 mA, either polarity. The stakes are the load, and they are a poor one: a few hundred ohms each in wet clay, tens of kilohms in dry gravel, so 50 mA is available only when the ground allows it. I don't mind whether you regulate current or set a voltage, provided the delivered current is flat to 0.5 % over the measuring part of the pulse and is itself measured to 0.5 % from 0.5 mA up. Pulses last 50 ms to 15 s, normally in the pattern plus, off, minus, off. Two stakes clipped together happens every week. The output must limit by itself, below 60 mA, and carry on afterwards. On our present equipment that mistake burns the current shunt.

**Receiver.** Signals from M to N run from tens of microvolts to ±5 V, sitting on an electrode self-potential of up to a few hundred millivolts that the reversing pulses are there to cancel. After ten reversals I want to resolve 5 µV on the small signals and hold 0.3 % of reading on the large ones. Input resistance has to be at least 1 GΩ, because the potential stakes may have 50 kΩ of contact resistance each. We often work beside pumping stations and pylons, so 50 or 60 Hz rejection is needed, and the raw samples (a few hundred per second, voltage and current taken together) should reach the laptop.

Sooner or later somebody will clip M and N onto the transmitter stakes. Full output, either polarity, indefinitely, must do no harm. Whatever protects the input must not spoil the gigaohm or add its own microvolts when the board is hot.

**Why this is harder than it looks.** Both halves are joined by the soil. When A and B reverse, the ground around M and N can move by 100 V or more relative to the transmitter, while the wanted difference between them may be 50 µV. Suppose there is 100 V between the receiver and everything else, and a gigaohm of damp board bridging them. That leaks 100 nA, which through a 50 kΩ stake is 5 mV. It reverses with the drive, so averaging does not remove it. My acceptance test: 200 V across A and B, M and N each tied through 10 kΩ to the midpoint of the load, and the reading stays under 50 µV.

The laptop may be on a mains charger, so neither the stake circuits nor the battery may be tied to USB ground.

**People.** 200 V DC at 50 mA can kill, and the stakes are metal in an open field. Output is allowed only while an external normally-closed emergency-stop loop is intact and a spring-return arm switch is held. Both must act in hardware, with the processor crashed or absent. Opening either brings the terminals below 50 V within 100 ms, whatever is or isn't connected to them. Stored energy on the high-voltage side stays under 0.1 J. A panel lamp and sounder show a live output, driven from the actual voltage and not from what the software believes.

**Power.** A 12 V lead-acid or LiFePO4 battery, 10.5 to 14.6 V at the board, on clip leads that will be reversed one day. Full output is 10 W, so expect a little over an ampere from the battery; typical ground takes 1 to 3 W. Between pulses, under 1 W.

**Connections**

| Where | What |
|---|---|
| Transmitter end | A and B, 4 mm safety sockets, 200 V |
| Receiver end | M and N, 4 mm safety sockets |
| Either end | battery, E-stop loop, arm switch, lamp and sounder |
| Either end | USB-C to the laptop, data only |

The sockets wire to the board, which slides into a 160 x 100 mm extruded case, so everything leaves through the two short ends, with transmitter and receiver leads at opposite ones. It works from -20 to 50 °C and gets condensation when it comes out of a cold van. I can coat it, but the insulation shouldn't depend on that.

Converter type, bridge, converter resolution or gain ranging, isolation parts and controller are all yours. The multi-electrode switch box is a separate unit, as are the inversion software and any wireless link.
