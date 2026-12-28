# Hydroponic dosing controller with isolated pH and EC probes

I run a small lettuce greenhouse with four nutrient reservoirs and I'm tired of dosing by hand. I want one board per reservoir that reads pH, conductivity and water temperature, and runs three small peristaltic pumps (acid, nutrient A, nutrient B) to hold the setpoints. It reports over Wi-Fi to the computer in the packing shed. If the network is down it has to keep dosing sensibly on its own.

The probes are ordinary lab types. The pH electrode is a glass combination electrode on a BNC: about 59 mV per pH unit, centred near 0 V, with a source impedance that can reach several hundred megohms when it is cold and old. The conductivity cell is a two-electrode K=1 probe on a second BNC and must be driven with AC so it doesn't plate; the range that matters is 0.5 to 4 mS/cm. Water temperature is a PT1000 on a two-wire lead about 2 m long. I'd like pH good to 0.05 and conductivity to 3 % after a two-point calibration.

Both probes sit in the same water. On the controller I bought before this one, pH jumped by half a unit whenever the conductivity reading ran, and drifted whenever a pump was on, because everything shared a ground through the tank. The pumps and a submersible mains pump are in that water too, and the mains pump leaks a little. So the probe circuits need to be isolated from the rest of the board, and from each other unless you can convince yourself that some other scheme keeps them from disturbing one another.

Power is a 12 V, 5 A plug-in supply shared with a fan. The dosing pumps are brushed DC gear motors, 12 V, 300 mA running and about 1.2 A stalled, on wires up to 3 m long. Pump speed should be variable and I want the board to notice a stalled or unplugged pump. Only one pump runs at a time.

Firmware will be on an ESP32-S3 module because I already have code for it. It should have a USB port for flashing, a small I2C OLED on a header, two buttons, and a float switch input that stops all dosing in hardware when the reservoir is low, whatever the software thinks.

The box is a polycarbonate one on a post: warm, very humid, sometimes splashed, 0 to 45 °C. Probe connectors and the USB port need to be on one edge, with pump and power terminals on the opposite edge, so the wet cables and the power cables enter from different sides. The board must fit within 120 x 90 mm. I will conformal coat it, but I can't coat inside the BNC, and a film of moisture across the pH input would swamp the signal, so think about where leakage could go at that node.

Choice of isolation method, ADC, pump drivers and supplies is yours. Two layers would be nice for cost, but not if it costs me the pH reading.
