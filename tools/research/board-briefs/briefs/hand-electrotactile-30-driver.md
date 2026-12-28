# Touch-picture driver for the back of the hand

Tiny current pulses through the skin can draw shapes you feel. Our university touch lab does it with a thin stick-on sheet of 30 electrodes, 5 by 6, on the back of the hand, and needs a driver that straps to the forearm. Volunteers are supervised, with ethics approval.

Any electrode must be able to source, sink or sit disconnected, so we can make a dot between any neighbouring two. Pulses are 1 to 5 mA, set per dot, up to 360 µs each way, positive then negative, with no net charge left in the skin. We want six dots going at 200 Hz, taken in turn. Dry skin may need 120 V to pass 5 mA; ten minutes later, sweaty, it needs a fraction of that, and the current must not jump. Idle electrodes must stay quiet, because people feel stray spikes.

Hardware, not software, must cap current at 6 mA and any pulse at 500 µs, and kill the high voltage if the processor hangs or the wearer lets go of a hand-held button. It must also be impossible to stimulate while anything is plugged in to charge.

It takes patterns over Bluetooth and reports poor electrode contact. A 600 mAh lithium cell should last a two-hour session. Keep the board under 80 x 50 mm. The sheet's connector is yours to choose, but sweat gets everywhere.
