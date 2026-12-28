# Eight-servo buffer that lets the puppet relax

When the controller in one of our animated puppets crashes mid-gesture, some of its eight hobby servos strain against the frame until something strips. I want a board between controller and servos that removes servo power when the pulses stop.

Controller side: eight 3.3 V signals on a ribbon with 3.3 V (20 mA available) and ground. Pulses are 1 to 2 ms every 20 ms, generated in software, all eight refreshed in the same loop. When the code hangs, the lines may freeze low or high. Both count as stopped, like an unplugged ribbon.

Servo side: eight standard three-pin headers and a separate 6 V, 10 A supply on screw terminals. The two sides share no ground. This is for noise, not shock protection. Pulse widths must come through within 2 µs.

Cut the power after 200 ms without pulses. Bring it back by itself after one second of good ones. The servos and their add-on capacitors total up to 5000 µF, and the supply shuts down if it sees more than 12 A, so the return has to be gradual. With all eight stalled at 10 A, I want under 0.1 V lost in the board.

Learned the hard way: a servo with no supply but a live signal wire half wakes up through its input and twitches.

No firmware, please; crashed code is why I need this. Two layers preferred.
