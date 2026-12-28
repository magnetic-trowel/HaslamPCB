# Classroom stopping-voltage head for a 1P39 phototube

Our school district's Planck's constant sets all die the same way: the reading creeps low, or somebody leaves the batteries on over a weekend.

Build me a replacement. A 1P39 vacuum phototube plugs into its octal socket on the board. Students light it with one of five LEDs, violet or near-UV through to yellow around 590 nm, chosen by a switch. The tube charges itself until no electron can get across, and that voltage, somewhere between 0.3 and 2.5 V, goes to banana jacks for any 10 megohm school meter. It should read positive and be within 10 mV of the tube's own voltage. A button discharges the tube to start again.

Each LED needs a full and a reduced brightness setting to show that brightness doesn't change the answer. On the old sets it did, by a few percent. The tube delivers only picoamps, and less as it nears the final voltage, so whatever you add to that node, discharge button included, must steal under 0.2 pA at 2 V. Teenagers touch the tube base, and July is humid.

Run it from AA cells, 40 one-hour lessons to a set, and have it switch itself off when forgotten. A flat battery must be obvious, never a wrong reading. We'll make a light-tight cover for tube and LEDs; controls and jacks sit outside it.
