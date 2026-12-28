# Engine controller for our student-built micro gas turbine

The controller on our gas turbine was made for model jets, and we have outgrown it. The engine is student-built, drives a small car and burns whatever sustainable liquid fuel we are testing that month. The old box won't let us change the start sequence or the fuel scaling, it hides why it shut down, and it died after one spark too many. We want our own board to do the whole job: start, run, protect and cool down the engine.

**The engine side**

- Shaft speed comes from a magnet in the compressor nut passing a passive pickup coil, one pulse per turn. We see about 50 mV peak when the starter reaches 5,000 rpm and over 1 V at full speed. Normal maximum is 105,000 rpm and the overspeed trip is 115,000.
- Four type K thermocouples: two in the exhaust, normally near 700 °C with 850 as the limit, and two at the bearings, up to 250 °C. They are the rugged kind with the junction welded to the sheath, so every one is connected to the engine casing. We want 5 °C from the electronics at 700 °C, ten readings a second.
- Compressor pressure from a 5 V ratiometric transducer, 0 to 4 bar gauge, and a fuel flow meter giving 5 V pulses up to 500 Hz.
- Outputs: a brushed fuel pump, 12 V and 3 A, with fine control at the bottom of its range because idle flow is small; two normally closed fuel solenoids, 12 V and 0.7 A each; and a brushed starter motor, about 10 A while cranking and 25 A if it is locked, also speed controlled.
- An on/off command to our igniter box's 12 V, 100 mA input.

**The igniter**

That box makes roughly 10 kV and sits 30 cm away. It stays separate and it is not your job, but surviving it is. It fires continuously for the first 20 seconds of a start, which is exactly when we depend on the smallest speed signal and on the exhaust thermocouples to spot a hot start. A degree is about 40 microvolts here. The spark current returns through the same engine casing that all four thermocouples touch, and the starter's current shifts that casing relative to the battery as well. On our last attempt the exhaust reading jumped by 200 °C with every spark burst and the software aborted a good start. The igniter command lead has also brought the high voltage home and killed the processor more than once.

**Shutting down**

The rotor stores little energy, so at full fuel with the load gone it can run from normal speed to dangerous in around a tenth of a second. Overspeed must therefore remove power from both fuel valves and the pump within 5 ms of the speed crossing the limit, and the valves must actually release quickly, not coast shut while their coil current dies away. This has to work with the processor hung, being reflashed or missing. Once tripped it stays tripped until someone presses reset. We need a way to prove the trip works before each run without spinning the engine to 115,000.

Losing the speed signal while the engine is running must also stop the fuel, yet at the beginning of a start there is no speed signal at all. Flame-out is slower: a thermocouple takes a second or more to notice, so firmware will judge that from speed and temperature together, and a second is good enough.

A stop loop runs through a button for the driver and one on the outside for the marshal. Opening it kills fuel and ignition directly. It should not kill the starter, because a hot engine that stops turning cooks its bearings. After any shutdown we crank gently until the exhaust is below 100 °C, so the board also has to stay alive if the driver turns the key off early.

**The car side**

Power is a 12 V LiFePO4 battery, 10 to 14.6 V, dipping to 8 V when the starter kicks in. The board must not reset during that dip. CAN at 500 kbit/s goes to the motor controller and the driver's display. USB is for the laptop, which is sometimes on its own mains charger. We also want a memory card that records everything at 100 Hz, including which protection tripped first. Firmware will be on an STM32, since that's what the team knows; pick one with enough timers.

**Mechanical**

The old enclosure stays: 160 x 100 mm for the board, all wiring on one long edge, USB and card on the opposite one. It rides beside the engine bay at up to 60 °C ambient, with plenty of vibration, so connectors must lock. Keep the thermocouple terminals away from whatever gets warm, because a temperature gradient across them reads as engine temperature.

How you keep the casing's movement out of the thermocouple readings is your call, as are the speed input circuit and the drivers. We can solder connectors ourselves. Four layers is fine.
