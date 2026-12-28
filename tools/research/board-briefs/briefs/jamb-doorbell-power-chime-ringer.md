# Doorbell camera supply that fits in the door jamb and rings the old chime

Purpose: power a 5 V doorbell camera in older houses without replacing the transformer or opening the chime box, and keep the mechanical ding-dong working. The installer connects the two bell wires at the door and nothing else.

What is in the wall:

- a 16 VAC, 10 VA bell transformer, 50 or 60 Hz. With no load and high mains its peaks can pass 30 V
- the chime solenoid, in series with us, so all our power comes through it. It takes about 0.6 A when rung
- up to 20 m of 22 AWG pair

On the board's other side are the visitor's pushbutton (a plain contact), the camera's 5 V feed, and one 3.3 V logic signal telling the camera the button was pressed.

The camera takes 0.2 A most of the time and 1.5 A for up to one second when it transmits, no more often than every 20 seconds. The 5 V must stay within 5 % through that. The transformer and chime cannot deliver the burst directly, so it has to come from energy stored on the board.

The chime must be silent unless someone presses. On the worst one we tested, hum begins at about 200 mA RMS, and narrow current peaks make it worse than the RMS figure suggests. Bursts must not show up as a twitch of the plunger.

A press has to ring at full strength within 100 ms. Ringing means closing the bell circuit, which takes away our own supply, and the press is exactly when the camera starts transmitting. Limit each ring to one second however long the button is held, and carry the camera through it. If someone hammers the button, the camera has priority and the chime can wait. The solenoid kicks back when the circuit opens. A dead or discharged board must not leave the chime energised.

The pocket is 32 x 85 mm and 18 mm deep, uninsulated, between -20 °C and 60 °C in afternoon sun, with condensation. That heat and the cold both matter for the storage parts. We expect five years of life.

Storage type, converter arrangement and AC switch are open. Two layers preferred.
