# CCS fast-charge controller for our club's converted classics

Nothing in a converted classic can talk to a DC fast charger, so all seven of our club's electric cars are stuck with slow AC charging. I'd like one board that we can build ten of, fit in any of the cars, and hand to a member who is good with spanners but not with a scope.

The board sits in the boot, up to 2 m of cable from a CCS Combo 2 inlet, and connects to the car's CAN bus. When someone plugs in, it wakes, talks to the charger, locks the plug, closes the two DC contactors when the voltages agree, and passes the charger the current limit the battery management system sends. When charging ends it opens the contactors, releases the plug and goes back to sleep.

The talking is the awkward part. The charger puts a 1 kHz, +/-12 V square wave on the control pilot wire, normally at 5 % duty for DC charging, and the car answers by loading the positive half down to 9 V and then 6 V. On that same wire runs a HomePlug Green PHY powerline modem, somewhere between 2 and 30 MHz. The board has to do both jobs without either spoiling the other.

We will use the firmware from an existing open project, so two chips are settled: a QCA7005 modem and an STM32F103RE. We can remap pins in the code. The modem boots from its own SPI flash, which we must be able to program in place. JLCPCB's stock of the modem is small, so we may buy and consign it.

What goes in and out:

- control pilot, proximity pilot and protective earth from the inlet
- six temperature sensors in the inlet (L1, L2, L3, N, DC+, DC-), PT1000 or 10 k NTC depending on the inlet brand; 3 °C at 90 °C is good enough
- plug lock motor, reversible, 12 V, 1 A running and 3 A if it jams, for under a second, plus its position feedback contact
- two contactor coils, 12 V, 2 A for the first 100 ms each, then held at about 0.6 A by PWM above hearing range
- a 0 to 5 V signal from a separate isolated board that measures the inlet voltage, and 5 V at 100 mA to run that board
- CAN at 500 kbit/s, with termination we can switch in or out
- a start/stop button and three 12 V indicator lamps, 20 mA each
- a wake line that can both wake us and wake the rest of the car, 12 V, up to 500 mA
- a debug and serial header inside the box

No high voltage comes onto this board, and it doesn't handle AC charging.

Power is the car's 12 V battery, always connected. Expect 9 to 16 V in use, 24 V for a minute if someone jump-starts from a lorry, the battery fitted backwards at least once, and the usual alternator-era spikes, because some of these cars keep their old wiring. The cars stand all winter, so asleep I want less than 200 µA from the battery with nothing plugged in. An earlier design we tried drained batteries through a pin nobody had thought about, so please check every path that stays connected. It must wake when a live charger is plugged in and when the button is pressed. Being plugged into a dead charger must not keep it awake.

Safety matters more to me than features. If the processor hangs, resets, is being programmed or loses its supply, both contactors must open without any software helping. One failed output must not be able to close both. A coil lead shorted to the chassis should cost us a charging session and not a board. The processor must be able to tell whether each coil is really drawing current, and to measure the 12 V supply so it can correct the hold PWM.

Coils and the lock motor switch amps on the same small board, off the same battery feed, as a receiver trying to hear a few millivolts at megahertz from the far end of a charging cable. Contactors chopping at 20 kHz have harmonics everywhere the modem listens. The symptom would be a charger that gives up at random halfway through a session, the hardest thing for us to diagnose. The pilot wire also comes from outside the car, so it needs static protection that does not swallow the modem signal.

All outside wiring should come in on one edge, through sealed automotive connectors with a few ways spare, and the inlet loom should be separable from the car loom. The closed box reaches 70 °C in summer and sits damp at -20 °C in winter. I'd like test points I can teach from. The supplies, output drivers, pilot coupling and the way the contactors are made safe are your choice.
