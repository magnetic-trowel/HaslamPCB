# Aluminium-core board that is the heating plate for low-temperature reflow

I'm building a small USB-C-powered hot plate for Sn42Bi58 paste, which melts at 138 °C. The controller already exists. This board is the plate itself: a single-layer aluminium-core PCB whose copper is the heater.

**Heating**
- Usable area 80 x 70 mm. The whole board can be up to 100 x 85 mm.
- The controller delivers up to 20 V and limits itself to 6.5 A and 95 W. I want close to that full power with the plate at 160 °C, and no less than 85 W with a normal spread in copper thickness.
- Copper gains about 55 % resistance between room temperature and 160 °C.
- Working temperature is 160 to 165 °C, never above 175 °C, for a few minutes per batch and hundreds of batches.
- Holding at 160 °C in still air, the usable area should stay within 5 °C from corner to middle.

**Work surface**
- It must be flat, with nothing standing proud in the usable area: no joints, sensors or screw heads.
- Boards with bare copper underneath will be slid across it, so heater voltage must not be reachable there.

**Sensing and safety**
- Two independent 100 kΩ NTC thermistors, one near the middle for control and one elsewhere as a check, each on its own pair of wires. With one copper layer they have to share the plane with the heater without upsetting its evenness.
- If the controller fails fully on, the plate would pass 300 °C. Provide for a one-shot thermal cut-off in the heater circuit, clamped to the plate, that acts on plate temperature whatever the electronics do.

**Connections and mounting**
- Heater and sensor wires all leave from one short edge, with strain relief.
- Joints must survive the working temperature.
- Four M3 fixings on stand-offs to a plastic base. They should leak little heat, let the plate expand, and never touch live copper.

I'd like ordinary 1 oz copper on 1.6 mm aluminium; tell me if its temperature rating won't stand this. Which side faces up, heater pattern and terminal style are yours. Please print the melting point and a hot-surface warning where I'll see them.
