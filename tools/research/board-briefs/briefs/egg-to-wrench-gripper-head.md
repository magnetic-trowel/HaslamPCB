# Gripper head that can hold an egg or a wrench

This is for the gripper on my small robot arm. It has one brushed 24 V gearmotor closing two fingers, and I'd like a round board, 50 mm across, that fits behind the motor and does the thinking. The arm's controller only has ordinary 24 V inputs and outputs, so there's no bus and no serial link.

It gets 24 V and ground, plus four signal wires in a 3 m cable:

- **Open** and **close**, 24 V in. With neither on, or both on, carry on with whatever you were doing.
- **Holding**, 24 V out: something is gripped at the set force.
- **Dropped**, 24 V out: it was gripped and now it isn't.

A small dial on the board sets the squeeze. I don't have force sensors in the fingers, so motor current has to stand in for force. The motor is about 24 ohms and pulls 1 A stalled. Useful grips run from 80 mA for an egg to 800 mA for a wrench. Moving freely the motor already takes 40 to 50 mA, and every start is a brief gulp of nearly the full amp that must not be mistaken for a grip. At the gentle end I'd like the current to stay within 10 mA of where I set it. The fingers also have momentum, and an egg won't wait for a slow decision. A full close can take up to two seconds.

The gearbox slips back if the motor is switched off, so it has to keep pushing. At 800 mA the motor would be making 15 W and would cook, so after a firm grip ease down to about half the current. It should then be able to hold for eight hours.

There's a microswitch that closes when the fingers meet with nothing between them. Use it if it helps.

If the signal wires break or the controller goes quiet, keep holding. After a power cut, don't move until told to. The outputs feed 10 mA inputs and will get shorted to ground or 24 V sooner or later.

Parts can go on both sides. Microcontroller or not, I don't mind, but if there is one I need a way to program it.
