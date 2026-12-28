# Doorbell flasher wired across an existing chime

**Request:** small box, sits on a shelf, flashes a bright white LED when somebody presses the doorbell. For homes where one or more people are deaf. The old chime stays and must ring exactly as before.

**Installation:** two thin wires from the box to the two chime terminals, up to 10 m. No polarity. Fitted by the householder, no changes at the button or the transformer. Box powered separately from a 5 V, 1 A USB adapter over USB-C, including when a C-to-C cable is used.

**What is on the chime wires**

| Condition | Voltage across the chime |
|---|---|
| Nobody at the door, plain button | 0 V |
| Nobody at the door, illuminated button | up to 2 V AC, permanently |
| Button pressed, weak 16 V transformer | sags to about 10 V AC |
| Button pressed, 24 V transformer, high mains | up to 30 V AC |
| Button released | solenoid kick, short, can reach hundreds of volts |

50 or 60 Hz. Mechanical solenoid chimes only.

**Behaviour**
- Any press of 0.25 s or longer gives a flash. First flash within half a second of the press.
- Flash for 10 s, then stop. Another press restarts the 10 s.
- Button held or stuck: keep flashing, but stop after 30 s and stay dark until it is released.
- Rate between 1 and 2 flashes per second. Never above three, because of photosensitive epilepsy. This has to hold during start-up and after a firmware crash too.
- No flash when USB power is applied or comes back.
- No flash from the lit button, or from a light switch or fridge starting nearby.

False alarms put earlier units in a drawer; so did missed visitors.

**Isolation:** bell wiring and USB side must not share any conductor. The USB adapter may also feed a phone or a PC, and old bell wiring is sometimes earthed, sometimes shorted to something it shouldn't be. The box must take no more than 10 mA from the bell circuit, so the chime neither hums nor loses strength. If the box is unplugged or dead, the chime works normally.

**Light:** one white LED, about 3 W during the flash, on the front of the board behind a diffuser. Should be noticed in a daylit living room from across the room. Current must be controlled; brightness should not change with the USB cable. The LED and its driver switching on must not upset the detector or reset the logic.

**Heat:** plastic box, no vents. Average during flashing is about 1.5 W, and the 30 s limit helps, but the LED still needs somewhere to put it.

**Also wanted:** a test button that runs the full 10 s sequence, and a dim green power light so people can see it is alive.

**Size:** board up to 60 x 60 mm. Bell wires on a two-way screw terminal at the opposite edge from the USB socket. Two layers.

**Open:** detection method, small microcontroller or plain logic, LED type and driver. No Wi-Fi, no app.
