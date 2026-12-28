# Cough button for a phantom-powered mic

**Need:** desk box for a radio presenter. Hold button, mic goes quiet. Release, mic is back. Nothing else audible on air.

**In/out:** female XLR from the mic, male XLR to the desk. Balanced, mic level. Condenser mics only, source impedance about 150 ohms, drawing up to 5 mA from the desk's 48 V phantom supply. Phantom must keep reaching the mic while muted.

**Mute:** at least 40 dB from 300 Hz up. Some low rumble getting through is acceptable. Released: under 0.5 dB loss, no added hiss or hum.

**Click:** the real problem. Both signal wires sit at tens of volts DC and the desk may add 50 dB of gain after us. Pressing or releasing must not put more than 200 microvolts of step between pins 2 and 3. Includes the first press, ten seconds after plugging in.

**Tally:** red LED, lit while muted. No battery or mains, so it runs from phantom too. Total draw for the box 1 mA maximum, muted or not. The desk's feed resistors are never perfectly matched, so any change in what we draw shows up as a thump.

**Abuse:** hot-plugging either XLR with phantom on, daily. No harm to box, mic or desk.

**Build:** metal box, tied to pin 1. Button and LED on the lid. All analog, no microcontroller.

**Open:** mute circuit, button type, whether the XLRs sit on the board, box size.
