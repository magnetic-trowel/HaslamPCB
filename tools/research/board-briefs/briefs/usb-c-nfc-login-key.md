# Batteryless login key, USB-C and NFC

I'm making an open-hardware FIDO2 login key for a keyring. Plug it into a laptop, or hold it against a phone. No battery.

## Size
18 mm wide, 45 mm long including the plug, 3.5 mm thick after I pot it in clear epoxy. I need a keyring hole at the far end. The USB-C plug is a real male plug and has to survive years of pockets.

## Electronics
- My firmware runs on the nRF52840. It handles USB and NFC card mode itself, but can't draw power from the field. No Bluetooth, so no 2.4 GHz antenna. Keys stay inside the chip.
- One touch pad, needed for USB logins only; on a phone the tap is the consent.
- One LED, and some way to program it before potting.

## The hard bit
The NFC loop shares the board with a metal plug shell and everything else, and must both talk to the phone and power the whole key. Design for a 1.5 A/m field and don't count on more than 2 mA average at about 3 V. A signature briefly draws more, and if the supply sags the phone just says "try again". A strong reader mustn't damage anything.

It must also behave if tapped while plugged in. Tuning will shift once it's potted, so leave me a way to trim it.

Rest is up to you.
