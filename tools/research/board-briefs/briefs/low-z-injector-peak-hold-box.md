# Eight-channel peak-and-hold box for low-impedance injectors

It takes eight injector outputs from an aftermarket ECU that can only drive high-impedance injectors, and drives eight low-impedance ones from the same signals. It replaces the ballast resistor packs on 1980s turbo cars, which add about a millisecond to the opening time.

| Connection | What is there |
|---|---|
| ECU side, 8 inputs | Open-collector outputs that pull to ground to inject. Expect up to 1 m of loom. Our input must look like a modest load to 12 V. |
| Injector side, 8 outputs | One low-side wire per injector, up to 2.5 m of loom. The other side goes straight to switched 12 V, not through us. |
| Supply | Switched 12 V and engine-block ground |
| Fault lamp | Low-side output for a 12 V, 2 W dash bulb or an LED |

**Load.** 1.5 to 3 ohm injectors, roughly 2 mH. Each needs full battery until the current reaches 4 A, then 1 A for the rest of the pulse. Left alone on 14 V, a 2.4 ohm one runs to 5.8 A. Some ECUs fire all eight together, so 32 A for a millisecond is normal, not a fault.

**Timing.** At 10,000 rpm each channel runs at 83 Hz and 85 % duty; ECUs that fire twice per cycle double the rate. Current should start within 20 µs of the ECU edge, and the channels should match each other. At the end of a pulse the current must fall from 1 A to nothing in under 0.1 ms, otherwise fuel keeps flowing after the ECU thinks it has stopped. The injectors and loom are happy with about 60 V.

**Supply behaviour.** 9 to 16 V running, 6 V during a cold crank, reversed battery, 24 V jump start for a minute. These alternators have no internal clamp, so plan for a proper load dump. At 6 V many injectors can never reach 4 A; the box must still open them and must not sit in the peak phase for ever.

**Heat.** It lives in a closed aluminium box behind the kick panel, up to 70 °C, no fan. One long wall of the box is available as the heatsink; harness connectors go on the opposite edge. Holding 1 A linearly from 14 V would burn close to 80 W across eight channels and is ruled out. The less obvious case is light throttle: pulses so short that they end near 4 A, sixteen times the stored energy of a normal turn-off.

An earlier box used one shared flyback transistor for the whole bank. It overheated on the road, turn-off became slow and the engine ran rich, yet looked fine on the bench. If the energy-absorbing part is failing or too hot, I want the lamp on. The lamp should also report an open or shorted injector, and a short must not take the other seven channels down.

**Safety.** Any input open, ECU off, or our own supply only half up: injectors shut. A channel stuck on fills a cylinder with petrol.

**Interference.** Each channel has to regulate its 1 A next to neighbours swinging 60 V, and there is an AM radio and a crank sensor nearby.

Whether there is a microcontroller, how the channels are grouped, and whether the turn-off energy is burned or returned to the battery are all open. No tuning software, no knobs.
