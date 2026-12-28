# Bench box that pretends to be a motor resolver

A servo drive that expects a resolver won't enable until it sees one turning, and most of the drives I get for repair come in without the motor. At the moment I spin a small motor with a cordless drill. I want a board that plugs into the drive's resolver socket and answers like the real thing, at whatever angle and speed I dial in.

A resolver has three windings. The drive feeds a sine wave into one, and the other two hand it back, scaled by the sine and cosine of the shaft angle. The drives I see send 2 to 7 V RMS at anything from 2 to 10 kHz. The windings return half of that, and I'd like a second setting for around 0.29. The box has to work from whatever the drive is sending at that moment, not from its own oscillator, because the drive compares the two. The returned wave should stay within 5 degrees of the drive's across that range.

It must do this:

- Held still, the angle is right within 0.1 degree all the way round. Sine and cosine channels only 0.35 % different in size already use that up at 45 degrees.
- Turning at up to 30,000 electrical rpm, either way, with smooth ramps. A small fixed delay at speed is fine if it's known.
- The excitation side should load the drive like a real winding, somewhere around 100 ohms of resistance plus 3 mH. Some drives trip if they see nothing connected.
- Both returns must float like windings, from each other, from the excitation and from my bench supply. Many drives bias those wires with some tens of microamps of DC to detect a break, and the box mustn't fight it or be upset by it.
- Faults I can switch in while it runs: any one winding open, sine or cosine shorted, sine and cosine swapped. A short must not hurt the box or the drive.

The lead to the drive is up to 5 m of shielded twisted pairs, one pair per winding. Every drive has a different plug, so give me pluggable screw terminals on the board. The drives' inputs are a few thousand ohms.

Power is the 24 V bench supply, 20 to 28 V, half an amp at most. I want to work it without a laptop: a knob, a few buttons and a small display on a header for angle, speed, faults and the measured excitation voltage. USB for scripted tests would be good too. The laptop is earthed and the drive's control electronics may not be, so the drive side should pass a 1.5 kV test to everything else.

The catch is where it lives. An open drive is switching 600 V a hand's width away, and that hash comes down the resolver cable with the signal. Inside the box, the processor and power converters are close to two analog paths that have to match to about a part in a thousand and stay matched as things warm up. Anything that shifts one path's size or timing and not the other's shows up as a false angle.

It goes in a steel instrument case, at room temperature, with drive terminals at one end and power and USB at the other. How you do the multiplying and the isolation is up to you. It never connects to motor power.
