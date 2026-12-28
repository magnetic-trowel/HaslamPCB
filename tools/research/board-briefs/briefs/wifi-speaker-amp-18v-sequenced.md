# Wi-Fi speaker amplifier that starts up every time

This is my third go at an amplifier for a wooden bookshelf speaker. On the first board the 18 V switch never turned on, and it died of a short. On the second, the protection chip clamped the 18 V rail at 5.6 V. Then the amplifier chip wouldn't answer over I2C because its supplies had come up in the wrong order.

One mono channel, 15 W into an 8 ohm full-range driver on 20 cm of wire. Power is an 18 V, 2 A brick on a barrel jack. Music arrives over Wi-Fi to an ESP32-S3 module, and the amplifier takes I2S. USB-C is for flashing only, with or without the brick connected.

The amplifier's logic supply and its 18 V have to rise and fall in the order the chip wants, including when somebody yanks the brick mid-song. No thumps. A shorted speaker lead should shut it down cleanly, not reboot the Wi-Fi.

Give me an LED per rail showing what is really there, a report to the ESP32 of which rail failed, and places to clip a scope on the audio clocks with a ground beside each.

It goes inside the speaker box, 90 x 60 mm at most. The amplifier's switching sits centimetres from the antenna, and the last board, once I had bodged it into playing, dropped its stream when the volume went up.
