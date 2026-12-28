# Last-resort ballast release for our uncrewed submersible

When everything else on our university team's underwater drone has died, this board still has to drop its weight so that it floats home.

It gets its own non-rechargeable lithium battery and has to last a year between changes, so about 20 µA average while watching. It fires if:

- the main computer's heartbeat (3.3 V, 1 Hz) is missing for ten minutes
- the mission timer runs out, 1 hour to 30 days
- our depth sensor (0.5 to 4.5 V output, 5 V supply) passes a set limit
- either of two leak probes gets wet

Two burnwire links hold the weight; cutting either drops it. They're steel, and corrode through in 6 to 15 minutes when seawater carries current from them to a return plate. They want 10 to 24 V; allow 500 mA each, in 2 °C water.

No single broken part on the board may stop a release or cause one. It must never fire on deck, so I'd like an arming plug, plus a test that proves both firing paths into a dummy plug.

What puzzles me: seawater touches the return plate and maybe a leak probe too, and the main 16 V battery may be flat, or not. None of that may drain our battery or look like a trigger.

It slides into a 70 mm bore tube.
