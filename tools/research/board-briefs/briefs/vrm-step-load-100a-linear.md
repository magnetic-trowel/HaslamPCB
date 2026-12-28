# Linear 100 A step load for low-voltage regulators

Bench loads are too slow, through their cables, for validating point-of-load regulators from 0.7 to 1.8 V. I want a small load board that mounts directly on the regulator's output and follows an analogue command.

- Command: 0 to 1 V from a function generator into 50 ohm, 10 mV per amp.
- Current: 0 to 100 A, in 1 µs either way, under 5 % overshoot. Any level between must hold steady.
- Monitor: BNC, 10 mV per amp into 50 ohm, 2 % accurate, honest to 10 MHz.
- Supply: 12 V bench brick, 2 A.

At 100 A/µs every nanohenry costs 0.1 V, and the rail may only have 0.7 V. Attachment, transistors and current sensing must share that. I can add pads or holes to my regulator boards, but the load must move between them with hand tools.

Paralleled transistors in linear mode tend to oscillate and share badly; neither is acceptable, even with a bank of ceramics as the source.

Generator, scope and regulator share earth. A few tens of millivolts dropped in the power return must not appear in the command or monitor.

Pulses last up to 1 ms. At 1.8 V that is 180 W, so average dissipation must be limited to 40 W in hardware, whatever the generator does. A fan is fine. With no command or no 12 V, it draws nothing.
