# Servo supply for a robot arm that pushes back

What would help my arm is a better power supply. It has eight big hobby servos, and when it drops or stops short they shove current back up their own wires. My present converter sees its output go high, decides something is broken and shuts off. Then the arm really drops.

I want a board that takes a 3S to 6S lithium pack (9 to 25.2 V, XT60 plug) and makes 6.0 or 7.4 V, chosen with a jumper. If the jumper falls out I want 6.0. It needs to give 10 A all day and 18 A for half a second when everything moves at once, without sagging more than about 0.3 V.

Going back, expect 5 A coming back for 100 ms, as often as every two seconds. The rail must never climb more than 1 V above its setting, and the converter has to carry on as if nothing happened. On the bench I run it from an ordinary lab supply, which can't take current either, so don't just pass the problem upstream.

Servos plug into eight normal three-pin headers. Their signal pins only need to come through to a row for my controller.

It's screwed to the arm's base on standoffs, no fan, in a room up to 35 °C. Anything up to about 100 x 80 mm fits. Please add a light for when it's soaking up energy.
