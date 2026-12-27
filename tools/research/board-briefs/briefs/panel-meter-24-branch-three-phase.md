# 24-circuit energy meter for one distribution board

I'm sick of stacking six-channel meter boards with a plug-in transformer for every phase. I want one for a whole 230/400 V, 50 Hz panel.

- **Currents:** 24 clip-on current transformers, 100 A to 50 mA, no built-in burden but with internal clamps that hold an open one to about 20 V, each on up to 3 m of twisted pair. Any one can be assigned to any phase in software.
- **Voltages:** three phases and neutral wired straight in, through fuses. These power the board; any one suffices.
- **Data:** wired Ethernet, with power and energy per circuit every second. Totals survive a power cut.

I need 1 % on active power from 1 A to 100 A, down to 0.5 power factor, once each transformer's error is calibrated out. A tenth of a degree between voltage and current costs 0.3 %. A 100 A circuit beside a 1 A one must not leak into its reading.

People will unplug a transformer with its circuit live, then plug it back in. That mustn't hurt them, the board or the other 23 readings. The transformer terminals and the network socket have to be safe to touch.

It goes in a DIN-rail box twelve modules wide, about 210 mm. All 48 transformer wires come in along one long edge, on pluggable terminals; mains and network go opposite. It gets to 50 °C.
