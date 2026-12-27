# Speed drive for a reused washing machine motor, 1.5 kW

**Interfaces and limits**

| Connection | What it is |
|---|---|
| Mains in | 230 V ±10 %, 50 Hz, protective earth, from a 16 A socket |
| Motor | Brushed series motor, field and armature brought out separately, 1.5 kW electrical input, 10 A peak limit, 2 m cable |
| Motor thermal cut-out | Normally closed contact inside the motor |
| Tacho | Two-wire coil on the motor shaft, in the same cable |
| Operator panel | Speed pot, start, stop, forward/off/reverse switch, run and fault lamps, 1 m cable |
| Emergency stop | Normally closed contact, separate from the panel stop |

The drive goes on small lathes and belt grinders that we rebuild for school and club workshops. The motors are scrap, no two alike. Triac controllers growl at low speed and the torque is lumpy. I want rectified mains chopped above 16 kHz, with the speed held by feedback from the tacho.

**Speed.** Settable from 300 to 12,000 rpm at the motor, held within 2 % from no load to rated load above 1,000 rpm, as far as mains voltage allows. Ramped start, and an adjustable torque limit.

**Tacho.** A typical one has eight poles, so four cycles per turn, and gives about 30 V peak to peak at 6,000 rpm. So expect about 1.5 V at 20 Hz up to 60 V at 800 Hz. The coil shares a cable with a lead switching 325 V at several amps, and the brushes arc. False edges from either make the drive hunt.

**What must never happen.** A series motor with no load has no natural top speed. If the tacho signal goes missing, the loop sees a slow motor and pushes harder, and the chuck or grinding wheel comes apart. So:

- An open or shorted tacho must be recognised before the first start, and must remove motor power within 200 ms while running. A jammed motor gives no signal either; shut it down too.
- Overspeed (assume these motors survive 15,000 rpm, no more) must trip by a path that does not rely on the processor or on the same signal conditioning as the speed loop.
- Whatever does the chopping may fail short. Something else must be able to disconnect the motor, and the emergency stop must act there directly.
- Direction may change only when the motor is at standstill and carrying no current, whatever the panel switch is doing.
- After a power cut or any trip, the drive stays off until someone presses start.

**Safety and heat.** People touch the panel, so its wiring needs reinforced insulation from the mains. The tacho coil sits inside a motor of unknown age, so do not treat it as safe to touch. Let the bus discharge below 50 V within 10 s of switch-off, or show that it hasn't.

The board mounts in an earthed steel box with metal dust about, so it will be sealed, with the hot parts clamped to the back wall. Ambient reaches 40 °C. Inrush must not trip a 16 A type B breaker, and the radio in the next room should stay usable. Power factor correction is not wanted.

Processor, switch, isolation, current sensing and reversing method are open. Terminals should take 2.5 mm² wire, power along one edge and panel wiring along the opposite one. No braking.
