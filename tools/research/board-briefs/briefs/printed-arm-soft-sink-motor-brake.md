# Soft-landing board for a printed robot arm that must not slam down

We build a six-stepper desktop arm from printed parts for makerspaces. When someone trips over the power cable, the motors let go and the arm drops onto the table, or onto a hand. Brakes are heavy and expensive, but with the coils of the shoulder and elbow motors shorted, the arm sinks at about 15 degrees a second.

We already have a six-axis controller. We want a small board between it and those two motors that does the shorting by itself.

**Connections**

- 24 V, from the same supply as the controller, on the cable that gets pulled.
- Two bipolar stepper motors, in and out: 1.5 A RMS per phase, 2 ohm, 3 mH, chopped at 24 V by the controller's drivers. Locking plugs.
- One enable line that shuts off just those two drivers. They run when it is pulled low and stop when it is released; the pull-up to 3.3 V is on the controller. The drivers themselves keep running until 24 V has sagged to about 8 V.
- A 3.3 V "arm" line from the controller, whose own watchdog drops it after a crash.
- An emergency stop loop, normally closed.

**The landing**

- Both phases of both motors are shorted whenever the board has no power. No battery: an arm on a shelf should already be damped.
- Lost 24 V, a dropped arm line or an open stop loop all do the same thing: drivers off, then coils shorted, within 10 ms. Any slower and the arm is falling too fast for the coils to catch.
- The short must never sit across a driver that is still switching, including at power-up and in a brown-out that recovers halfway. No firmware on this board.
- Afterwards the arm stays limp until the arm line goes low and then high again. Power returning is not permission to move. The controller can be alive on USB with 24 V off, so that line may already be high when power arrives.

One light for "armed". It lives in the arm's base beside the controller, at up to 45 °C, in about 80 x 60 mm. The motor wiring is noisy, and a false landing in the middle of a class is a nuisance. How you short the coils is up to you.
