# Single-door controller powered by its network cable

Every door at our makerspace has a lock supply up in the ceiling with a dying battery and a mess of splices. I want one network cable to each door with everything on one board.

The cable brings 802.3at power, 25.5 W at the board at best, and 10/100 Ethernet. On the door side:

- two OSDP card readers on one RS-485 pair, up to 60 m of Cat5e, 12 V at 150 mA each
- one lock output, 12 V or 24 V chosen at installation, 500 mA continuous
- door contact, exit button and fire-alarm contact, all dry contacts

All our locks release when power goes away. Most are magnets. One is a bolt that pulls 1 A at 12 V for a quarter of a second, then settles to 300 mA. On the last controller, that bolt pulled the supply down, the readers rebooted, and the door sat clicking. Every release also kicked back into the reader wiring until a transceiver died. Neither may happen here.

The fire contact is closed in normal use. If it opens, or its wire is cut, the lock loses power through hardware alone and stays off until the contact closes again. The exit button must also free the door for about five seconds with the processor hung.

Some of our older switches only supply 13 W class power. The board should know what it was granted and, if the fitted lock won't run on that, say so over the network rather than reboot forever.

Firmware has to do TLS to our server, the OSDP secure channel with polling every 50 ms, and an offline list of 500 cards for when the network is down. The processor is your choice, but give the keys somewhere sensible to live.

People touch the field wiring and it wanders all over a metal door frame, so it must be isolated from the network cable to the usual 1500 V. The board lives in a closed plastic box, 150 x 100 x 45 mm inside, above a ceiling tile at up to 50 °C. Network on one side, pluggable field terminals on the other.

No Wiegand, no battery, no Wi-Fi.
