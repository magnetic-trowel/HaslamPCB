# PC adapter for original arcade cabinets, with a monitor guard

A small PC can stand in for a dead arcade game board, but it speaks the wrong video, sound and controls, and it can kill the monitor. Nine cabinets at a youth centre need one adapter that plugs into the JAMMA harness, with no wires cut.

**Cabinet side:** the 56-way, 3.96 mm pitch JAMMA edge that a game board would have. The harness supplies 5 V at 2 A and 12 V at 1.5 A.

**PC side:** VGA socket, 3.5 mm stereo audio socket and USB, all on the opposite edge. The PC is powered separately.

**The guard matters most.** Our monitors run at 15.7 kHz. A PC starts up at 31.5 kHz, and any student can pick a wrong mode later. We have already lost one monitor and can't replace the tubes. The monitor should see nothing until the line rate has been steady between 15 and 16.5 kHz for a moment. If it goes too fast, too slow or disappears, cut both sync and picture within four lines. This has to work with the USB unplugged. A light shows its verdict.

**Picture:** the PC sends 0.7 V video and separate sync pulses of either polarity. The monitor wants combined, negative-going 5 V logic sync, and colours at up to 4 V peak into 1 kilohm or more. One knob should set all three colours together from 1 to 4 V without tinting the picture. Games run up to 640 pixels across, so edges must be crisp.

**Sound:** mix to mono and drive the cabinet's 8 ohm speaker at about 5 W, with a volume knob. Neither speaker wire is grounded. The amplifier shares a ground with the video, and the PC and cabinet supplies meet here too. On our breadboard, bass notes made the picture ripple.

**Controls:** the standard JAMMA inputs plus buttons 4 and 5 for each player, all switches to ground on up to 2 m of wire. The PC sees a USB game controller, with under 5 ms of delay. USB also drives two coin counters, 12 V coils at up to 250 mA each.

It must survive the PC being on while the cabinet is off, and shorted speaker wires. Parts choice is yours. Two layers if the picture stays clean.
