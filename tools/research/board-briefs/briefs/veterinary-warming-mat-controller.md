# Warming mat controller for animals under anaesthetic

Patients at our small veterinary surgery get cold on the table, so we warm them, and we've seen burns from ordinary heating pads. An animal under anaesthetic can't move away or complain. The mat we're having made is safe on paper, but I want a controller that can't turn it into a hazard.

The mat runs on 24 V and has four separate heating zones of 20 W each. The mat maker will build in whatever temperature sensors you ask for, and everything reaches the controller through one 2 m detachable cable. Power comes from a bought 24 V, 5 A medical-grade supply.

We set one surface temperature between 36 and 40 °C, usually 39. Each zone should hold it within half a degree at its sensors. The zones matter because a cat covers one and a labrador covers four.

What I care about most is that no single fault may overheat any zone. That includes a transistor failed on, a crashed processor, a broken or shorted sensor wire, or a cable half plugged in. Something separate, with its own sensors and no software, should cut the heat at 42 °C, give or take half a degree, and stay off until one of us resets it. If that backup has quietly died, I want to know before the next patient, not during.

The sneaky one is a sensor that comes unstuck from the mat. It reads cool, looks perfectly healthy, and the controller responds by heating harder.

We also use electrosurgery at the same table, which upsets every cheap gadget in the room. It mustn't cause a wrong reading or a false all-clear.

On the front I'd like the set and actual temperatures, up and down buttons, a light per zone, and an alarm we can hear over the monitors. It clamps to the table leg and gets wiped down with disinfectant, so no vents or fan.

How you do the sensing and the independent cutoff is up to you. It isn't being sold, and formal certification is a separate job. No app or Wi-Fi, please.
