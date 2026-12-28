# Workshop analog HAT: eight inputs that survive 24 V

The pressure, level and temperature transmitters in the workshops I fit out all give 0-10 V, and a Raspberry Pi 4 or 5 logs them. I need a HAT+ with eight 0-10 V inputs that forgives bad wiring.

The sensors run from a separate 24 V panel supply that shares its 0 V with the Pi. Sooner or later someone puts +24 V straight onto a signal terminal and leaves it there till Monday. Nothing may be damaged, and the other seven channels must go on reading correctly. The panel is often live while the Pi is switched off, and that must not half-power the Pi through the inputs.

My last HAT let readings jump from one channel to the next, even with unused inputs grounded. I don't want to see that again.

Accuracy: 0.2 % of range from 5 to 45 °C, after one calibration. One reading a second from every channel is plenty. Each input should load its sensor with at least 100 kilohms.

Standard HAT outline and holes, with the ID EEPROM, powered from the Pi header. Pluggable screw terminals I can reach with the HAT fitted: one for each signal, and a 0 V for every two channels. Two layers. No isolation needed.
