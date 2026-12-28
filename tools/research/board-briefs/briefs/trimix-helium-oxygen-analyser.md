# Handheld helium and oxygen analyser for trimix

Before a cylinder of trimix is dived, its oxygen and helium fractions are checked, often on a boat, and written on the tank. This board is for a pocket analyser fed by one gentle gas stream. No reading is better than a wrong one.

**Measurement**

- Oxygen from 5 to 100 %. Within 1 % absolute up to 40 %, within 3 % above that.
- Helium from 0 to 95 %, within 2 % absolute, the balance being nitrogen.
- Settled within about a minute at 0.5 L/min, ambient pressure.
- Calibrated on site with dry air for both channels and pure helium for the second helium point. Pure oxygen is available too.
- Works from 0 to 40 °C, even straight from a hot car.

**Sensors**

- Oxygen: a replaceable R-22D-compatible galvanic cell on a short lead with its 3-pin Molex plug. New or old, it gives about 8.5 to 14 mV in air, in proportion to oxygen pressure.
- Helium: by thermal conductivity, using heated elements, one in the sample and one in still reference air. I will machine an aluminium gas block to suit the elements you choose, holding both at one temperature. The gas can be pure oxygen, so nothing in it may pass 100 °C, even after a fault.

**Power and controls**

- One lithium-ion cell of about 1000 mAh, for a day's diving. USB-C charging; it need not measure while charging.
- Sunlight-readable display, two buttons, one buzzer.

**Faults it must catch**

Oxygen cell missing, open or worn out; heated element open or shorted; calibration absent or implausible; battery too low to trust the result. Each blanks the affected reading and says why.

**What worries me**

The helium signal is a tiny temperature change. My breadboard version showed 3 % helium in plain air once the backlight had been on for ten minutes, and it moved again when I turned up the flow. The oxygen channel is only millivolts, next to heaters and a display drawing pulses.

**Mechanical**

Board within 110 x 65 mm, gas block at one end, USB-C at the other. Salt air, damp hands.

Processor, display type and the way the elements are driven are open. No wireless, no data logging.
