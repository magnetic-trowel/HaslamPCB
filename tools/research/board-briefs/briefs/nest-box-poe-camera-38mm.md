# One-board wired camera, 38 mm square, no cloud

The open network camera I used to fit was two little boards joined by a flat flex. Every time I opened a housing to refocus it, the flex popped out or tore, with me up a ladder. There are about sixty to keep going, some in nest boxes for a wildlife trust, some watching rows of 3D printers. The cheap replacements want an account on somebody else's server. I want one board with everything on it that gives an RTSP stream on the local network and never needs the internet.

The board is 38 x 38 mm, because that is what the housings and screw-on M12 lens holders are made for. Sensor in the middle of the front face, lens holder over it (two screws, 20 mm apart), four corner screws on 34 mm centres. Stray light must not reach the sensor through the board from the back.

There's no room for an RJ45. Use a small locking 8-way connector on the back for the usual moulded pigtail with the socket on the end. The magnetics are on your board. It has to work from any ordinary 802.3af switch or injector on up to 100 m of cable, some of it outdoors, and stay in class 1 (3.84 W at the camera). I reckon the processor and its memory take about 1 W, the sensor and odds and ends 0.4 W. Keep the PoE side properly isolated: the printer cameras get bolted to earthed metal.

Processor is the Rockchip RV1106G3, since our firmware already runs on it. It has its RAM inside, plus the H.265 encoder and the 100 Mbit PHY. The sensor should be a current 4 or 5 megapixel colour part with a two-lane MIPI output and decent low-light performance. I want full resolution at 20 frames a second. Give it enough flash for a Linux image with a fallback copy.

What spoils most small cameras is heat. A nest box is dark, so the sensor runs at high gain, and its dark current roughly doubles with every 6 to 8 °C. On this board it shares 14 square centimetres with a power converter and a busy processor. I'll supply an aluminium shell, about 100 square centimetres outside, that can press on the back through a thermal pad if you leave it a flat area. Outside air runs from -10 to 45 °C. After an hour of streaming in the shell, the sensor should be no more than 30 °C above that. The sensor's analogue supply matters as well: on one make I could see faint rolling bars in dark scenes that came from the power converter.

A few other things:

- A red light on the front that is on whenever the sensor has power. Wire it so that no software can stream with it off.
- A switched output for an external infrared lamp, 5 V at 100 mA, on a small two-pin connector.
- A way to recover a dead unit on the bench over USB, and a serial console. I must reach both without taking the lens off.

No microphone, Wi-Fi or battery. The housing keeps rain out, though it will sweat in winter. I know the image sensor will probably have to be bought in and sent to the assembler. Choice of sensor, flash, PoE converter and layer count is up to you.
