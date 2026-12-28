# Pocket genlock master for LED-wall shoots

A small box that gives every camera, the LED wall processor and the sound recorder the same timing reference on set, so a two-person crew doesn't have to rent a rack generator. If cameras and wall drift apart, the picture shows a rolling band, and nobody notices until the edit. It sits on a cart, gets knocked, and has cables plugged and pulled while it is running.

**Outputs**
- Six BNC sync outputs, 75 ohm, each set independently to black burst (525 or 625 line) or HD tri-level sync (720 and 1080 formats, ±300 mV).
- One BNC word clock at 48 kHz, at least 2 V into 75 ohm, locked to the video.
- Frame rates 23.98, 24, 25, 29.97, 30, 50, 59.94 and 60. The 1/1.001 rates and the integer rates are two separate families; only one is active at a time, but outputs within a family can differ in format and stay frame-aligned where the rates allow.
- Sync levels within 5 % at the box, driving up to 50 m of terminated cable. All six edges within 10 ns of each other at the connectors.
- Shorting or unplugging one output must not move the others.

**Reference**
- One BNC input accepting black burst or tri-level from a house generator or another of these boxes.
- With no reference it free-runs within 1 ppm from 0 to 40 °C.
- When the reference disappears, outputs carry on without a jump. When it returns, the box eases back into step instead of snapping, however long that takes.

**Timing quality**
- Tri-level edge jitter below 500 ps peak to peak, measured above 10 Hz. The edges take about 54 ns to rise, so a few millivolts of noise on the waveform is already the whole allowance.
- Whatever steers the oscillator shares a box with a battery converter, a charger and seven cable drivers. A slow wobble there goes straight to every output, and it is what I would worry about first.

**Power**
- USB-C, 5 V 3 A, and an internal single-cell lithium pack of about 20 Wh.
- Five hours on battery with every output loaded. I expect roughly 3 W from the pack; tell me early if your design needs much more.
- It charges while working. Plugging or unplugging USB must not disturb the outputs in any visible way.

**Controls**
- A small OLED, a rotary knob with push, and a lock indicator visible across a room. Settings survive power-off.
- USB data for firmware updates only. No wireless.

**Mechanical and surroundings**
- Aluminium extrusion, with a board no larger than 160 x 100 mm. All eight BNCs along the long rear edge if they fit, otherwise split them sensibly. USB-C, knob and display at the front.
- No fan, because we record sound next to it. 0 to 40 °C, sometimes in sun.
- The cart, wall and cameras are often on different mains circuits, so the coax shields carry hum current and get static discharges from people walking on stage carpet. How the shields meet the box and circuit ground is your decision.

I have no attachment to a particular clock chip, FPGA or processor. A video clock generator, a programmable-logic design or a mix are all fine, provided the parts can be bought in tens. Timecode, SDI video and network time are out of scope.
