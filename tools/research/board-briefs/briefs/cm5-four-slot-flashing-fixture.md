# Four-up flashing jig for Compute Module 5

The programming fixture we bought for our old boards is discontinued and never knew about the Compute Module 5, so I'm building my own. We ship about 300 devices a month, and somebody currently loads the eMMC one module at a time on a development board. I want four slots: drop modules in, press a button, come back to four green or red lights.

One USB cable goes to the bench PC, which runs the usual rpiboot tool and writes the image. That same cable must also let my script switch each slot, read its current and set its lights. The loader only uses USB 2.0. About ten minutes for four 4 GB images side by side is fine.

Power is a 12 V, 8 A brick. Each module wants 5 V at up to 2.5 A and must never see less than 4.75 V, connector drop included. Each slot is switched separately, because these modules only re-enter the loader after real removal of power. Sooner or later someone will fit a module with a dead short on it; the other three have to carry on writing without a glitch.

Current tells me which modules are bad. A healthy one held off by its power-enable pin draws about 1.3 mA; shut down but enabled, about 3 mA. I need to tell those two apart reliably, then follow the same slot up to 2.5 A within 2 %.

The boot-select pin must be low within 2 ms of 5 V arriving, and nothing may drive a module's pins before its 5 V is up. A "safe to lift" light per slot should mean that the slot is truly discharged and not being fed through USB or a control line. A second after switch-off is soon enough.

The module's 100-pin, 0.4 mm connectors are rated for around 30 matings, which is under two weeks here. So each module will plug into a cheap throwaway adapter board, a separate job, and the adapters plug into this one. Pick a sturdy connector for that joint that carries 2.5 A and 480 Mbit/s USB. People press down hard with both thumbs, so the board mustn't flex.

Bench use, bare board on standoffs. No Ethernet or HDMI.
