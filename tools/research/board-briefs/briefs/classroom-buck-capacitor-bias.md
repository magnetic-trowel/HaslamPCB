# Classroom buck that shows ceramic capacitors disappearing

You've built far more converters than I have, so could you draw this one for my evening class? I want students to watch a ceramic capacitor lose its value while soldered to the board.

It's a plain step-down converter: 24 V in from a 4 A desktop supply, 3 to 18 V out on a knob, up to 3 A into a bench load, all on 4 mm banana sockets. Three output banks, ceramic, polymer and aluminium electrolytic, all with the same marked capacitance, each switched in by hand, alone or together. The switching frequency must stay fixed from half load up: 6 V and 18 V then give the same inductor ripple current, so any difference on the scope comes from the capacitor. With the ceramics it should be obvious on a cheap 20 MHz scope.

What worries me is the switches. They sit in series with parts of only a few milliohms, and then we'd be studying the switch. We need proper scope probe points, no long ground clip, at the output and the switching node.

Students will flip an empty bank onto a live 18 V output, select no bank at all, short the output and reverse the input. It has to survive all that and work again.

No microcontroller. Label everything, keep hot parts away from fingers, and use two layers if you can.
