# VGA and PS/2 bridge so an IP KVM can run an old lab PC

Our diffractometer is controlled by a 1995 PC that cannot be replaced, because the interface card only fits that machine. We would like to operate it from outside the lab with a modern network KVM, but the KVM only understands HDMI and USB. This box sits between the two and is left on permanently. It succeeds if I can read DOS text on the remote screen without squinting, and enter the BIOS setup after a cold start.

**Old PC side (one edge)**

- VGA input on a normal 15-pin socket, 1.5 m cable, 0.7 V video into 75 ohm, separate 5 V syncs of either polarity.
- Modes that must work: 720x400 text at 70 Hz, 640x480 at 60 Hz and 1024x768 at 60 Hz (65 MHz pixel clock). Anything above is a bonus.
- The PC should find a monitor description when it asks for one. Older drivers never ask, and that must work too.
- Two 6-pin mini-DIN sockets, keyboard and mouse, joined to the PC by male-to-male cables. The box plays the part of both devices: open-collector clock and data at 5 V.

**KVM side (opposite edge)**

- HDMI output, passed through at the incoming resolution. No scaling, no audio.
- A USB host port. The KVM presents itself there as a USB keyboard and mouse, usually a composite device at full speed, so the box has to be the host and supply its 5 V, 100 mA at most.
- USB-C for power only: 5 V from a wall adapter. Please stay under 700 mA in all.

**Behaviour**

- The PC checks for a keyboard within the first second or so after power-on and stops with an error if none answers. The box must be ready at any moment, and must notice the PC restarting.
- KVM mice often report absolute position, PS/2 only knows relative movement. Firmware is mine, but leave memory for it, plus a USB or serial way to load it and a debug header.
- Two LEDs: video locked, and keyboard link alive.

**What worries me**

The pixel clock never comes down the cable. It has to be rebuilt from line sync, 800 to 1344 pixels for each pulse, and any wobble makes the edges of letters shimmer. The cheap converter we tried did exactly this, and it was worse with its USB port in use. I would like the sampling point steady to about a tenth of a pixel, 1.5 ns at the top mode.

The PC is earthed through the instrument and the KVM through the server rack, so mains current will flow through the cable shields. I don't ask for isolation, but there should be no rolling bars in the picture.

Neither machine may power the other through this box. With the PC switched off, nothing may creep into it through the VGA or PS/2 pins; with the box unpowered but still connected, it must not drag down any of the PC's lines.

A single-chip VGA to HDMI converter is welcome if it holds lock well (the MacroSilicon MS9288 family is one I can buy). I would rather not have an FPGA. Choice of microcontroller, supplies and board size is yours; it will go in a plastic box on top of the PC. Four layers is fine.
