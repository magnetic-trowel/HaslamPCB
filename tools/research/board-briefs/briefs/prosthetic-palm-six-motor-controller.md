# Palm board for a six-motor prosthetic hand

The artificial hands we fit have three boards in the palm. I want one.

Six little geared 6 V brush motors: one per finger and two at the thumb. Each takes a quarter amp moving and 1.3 A jammed. Jammed is normal here: that's what gripping is. On touch, a motor should ease off within 50 ms, then hold with 0.3 A or less. The gears mostly hold. Never pull over 5 A altogether.

Each motor has a small position pot on its joint. Two muscle sensors in the arm socket, already amplified to 0-3.3 V, share 25 cm of cable with the battery. They need 3.3 V, 5 mA each, from the board. A gentle squeeze is about 100 mV; on the old hand a motor starting up looked like another squeeze, so it gripped harder.

Battery: two-cell lithium, 6.0 to 8.4 V, charged off the arm. When nearly flat, open the hand once and stop. A crash or restart must never close it.

We set grips by Bluetooth from a phone through a silicone glove.

Space is 55 x 60 mm with the thumb-side bottom corner cut off, 20 mm each way, and 9 mm thick including plugs. Finger wires leave at the top, thumb wires at that cut corner, arm cable at the wrist. It's sealed with no airflow, so keep the board under 1 W while holding.
