# Silent focus motor driver for a microscope

On microscopes used to record from nerve cells, the focus motor's chopper driver shows up in the recordings, even with the motor stopped. I want a one-axis driver that is linear throughout: with the motor holding, nothing on the board or motor cable may switch, clocks included.

The motor is a two-phase, four-wire stepper: 200 steps a turn, 0.6 A peak per phase, about 5 ohms and 6 mH each. It sits on 2 m of shielded cable. I need 1/64 microsteps that come out even, so both phase currents within 1 % of full scale of where they should be, and up to two turns a second.

Step, direction and enable come from the customer's motion controller at 3.3 or 5 V, good for 10 mA a line. Keep its ground off ours. Power is a linear bench supply with positive and negative outputs, up to 15 V and 1.5 A each. Tell me what voltage to set: higher than the motor needs just cooks the board.

Expect 10 W or so of heat while holding: the current must stay on, because dropping it moves the focus. I can bolt it to an aluminium plate; no fan. The image mustn't creep as it warms up.

The last linear driver I tried sang once the long cable was on. And unplugging the motor live mustn't kill it.
