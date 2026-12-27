# Controller for a warm-air newborn warmer, 24 V, with isolated skin probes

The newborn warmers in our district hospital fail when the mains goes off, or when a cheap controller dies unnoticed. A university workshop is building us a simple warmer, a blower pushing air over a heater into a cot, and I need a controller for it that I can trust and repair. Approval testing is the university's job, but the board must not make it impossible.

**What it controls.** A 24 V resistive heater, 150 W at 24 V, and a 24 V brushless blower drawing up to 0.6 A, with a 5 V PWM speed input and open-collector tachometer. Both are on cables under 1 m. The nurse sets a skin temperature, normally 36.5 °C, and the board holds the baby within a few tenths of a degree. With no skin probe fitted it holds a set air temperature instead.

**What it reads.** Two skin probes on the same baby, of the common 400-series type (2252 ohm thermistor at 25 °C, on a 6.35 mm plug), which we stock. The electronics may add no more than 0.1 °C of error between 30 and 42 °C, without the current through the probe warming it. Two air probes of your choice sit in the duct after the heater and at the cot, on 1 m leads.

**Power.** An external 24 V, 250 W medical supply, plus a 24 V lead-acid battery (two 12 V, 17 Ah blocks) with its own charger outside this board. The battery terminal can be anywhere from 21 to 29 V. At the top of that range the heater draws 7.5 A and gives nearly 220 W, so duty has to be corrected for voltage and capped at 150 W average. Changing over must not reset anything or let the battery feed the supply. Average load is around 80 W, so I expect about three hours. Disconnect the battery before it is ruined, with an alarm well ahead. Somebody will connect it backwards one day.

**The baby's side.** The probes touch a wet newborn who may also be wired to a monitor and a drip pump. Treat them as a body-floating applied part. The barrier between the probe circuit and everything else should amount to two means of patient protection at 230 V mains, including its supply and its data path. Don't rely on the approved power supply for any of it: supplies here get replaced with whatever is in the market. Leakage through it must stay far below 100 microamps, including through the capacitance of the parts that cross it. Meanwhile the front end resolves hundredths of a degree next to a switched 7 A heater.

**What must never happen.** Any single failure has to end with the heater off and an alarm sounding. The ones we know:

- A skin probe comes unstuck. It reads cold, looks electrically healthy, and the controller answers with full heat. That has to be caught.
- Fluid gets into a probe plug. The extra leakage makes the baby look warm, so the warmer quietly goes cold.
- The blower stops or its filter clogs. The heater then cooks within seconds, so cut it on loss of airflow, before any temperature rises.
- The heater transistor fails shorted. Something else must be able to break the heater current, and be proven to work at every switch-on.
- The processor hangs, or firmware is simply wrong. An over-temperature trip at 38 °C on the cot air must act without any software, from a sensor and circuit the main control does not share, and stay tripped until a person resets it.
- Everything loses power. The alarm must still sound for ten minutes with supply and battery both gone.

**The panel.** Two large three-digit LED displays for measured and set temperature, readable across a dim ward, four sealed buttons, and lamps for heater, battery, probe and high temperature. The sounder must be heard in the next room, and muting lasts a few minutes only. Keep the last 72 hours of temperatures and alarms for me to read over USB at the workbench, never with a baby connected.

**Where it lives.** In a box beside the air duct, not in it: we often run oxygen, and nothing that sparks may be in that stream. The ward is 20 to 35 °C, humid and dusty, and the box gets no fan. Probe sockets go on one side of the box, power and heater on the opposite side. Heater, blower and battery connectors must not fit each other's places, because cables get swapped at three in the morning. The board can be up to 200 x 140 mm.

I need to repair this locally, so use packages a good technician can replace and labelled test points. Processor, isolation method, measuring circuit and the form of the independent trip are your choice. With it I'd like a one-page table showing what detects each failure above and what turns the heater off. No Wi-Fi.
