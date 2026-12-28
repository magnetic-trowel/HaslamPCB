# Balancing robot whose circuit board is the body

The balancing robots at our small science centre are three breakout boards and a nest of jumper wires, and every week a wire falls out. I want one board that is the robot: it stands upright, wheels at the bottom, brain plugged in, nothing to come loose.

**The parts I'm keeping.** The brain is a Seeed XIAO ESP32C3 in a socket, so I can swap a dead one in a minute. The motors are two 6 V N20 gearmotors with magnetic quadrature encoders, on six-way plugs, bracketed to the lower edge of the board. Ours draw about 150 mA each when balancing and 1 A stalled. Power is one 18650 cell in a holder on the board. The board should be about 80 mm wide and 60 mm tall: the two motors end to end need most of that width, and so does the holder, so plan around them.

**What it does.** The XIAO reads a motion sensor a couple of hundred times a second, reads both encoders, and drives each motor in both directions with proportional speed control. Visitors steer it from a phone over Wi-Fi or Bluetooth. I also want the firmware to see the cell voltage, so it can sit down politely before it goes flat. That uses about every pin the XIAO has, and three of them decide how it boots, so check that a wheel stopped in an awkward position can't keep it from starting.

**Power.** The motors need a steady 6 V while the cell goes from 4.2 V down to about 3.3 V in use. Both motors stalled is 12 W, which means roughly 4 A from a nearly flat cell. I buy high-drain cells, but the board must protect against a short, over-discharge and a cell put in backwards, because one will be. When a visitor slams it from full forward to full reverse the motors would like to take about twice their stall current. Limit it if you like, but the XIAO must not reset. A reset means a fall, and then a crying child.

It should balance for two hours on a 2600 mAh cell. I'd like one USB socket for both programming and charging, the XIAO's own. Its built-in charger connects through pads underneath that my socket won't reach, so the board needs its own. Overnight is quick enough. The motors stay dead while it's charging, and also whenever the XIAO is missing, resetting or being programmed.

**What went wrong last time.** The motion sensor. On the old robots it sits wherever the breakout fitted. It picks up gearbox buzz, and the heading drifts when the motors pull hard. A degree of false tilt and the robot wanders off across the table. Please think about where on this board the sensor is quietest, and tell me why you chose it. The converter and the motor wiring are on the same small board, so there's no far corner to run to. The XIAO's antenna is separate, on a little cable, and needs somewhere to stick.

I need a proper power switch, a light that shows charging, and rounded corners. It will fall on its face twenty times a day, so nothing tall or fragile on the edges that hit first.

Choice of sensor, motor drivers, converter and charger is yours. Two layers if you can. I'll write the firmware and print the wheels and bumpers.
