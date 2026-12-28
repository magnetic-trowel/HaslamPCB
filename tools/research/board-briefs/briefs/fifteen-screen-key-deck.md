# Key deck with a real little screen behind each of 15 keys

I edit video and want keys whose pictures change with the program. The shop version is one big LCD under rubbery buttons. I want 15 separate screens and keys that properly click.

The mechanics work already: a printed frame holds each screen still, a clear cap slides over it, and a leg on the cap presses a low switch beside the screen. Keys are 5 x 3 on a 24 mm pitch. The screens are ER-TFT0.85-1 panels: 0.85 inch, 128 x 128, GC9107 controller (SPI, 12-pin solder tail that folds under). Each covers 17.6 x 20.8 mm, so tails and switches have to share what's left.

My PC draws the pictures and sends them over USB-C. I'd like all 15 at 30 frames a second in 16-bit colour. That's 118 Mbit/s of pixels, and getting them from one cable out to fifteen panels is where I'm stuck.

Each backlight is one white LED, 3 V and up to 20 mA. I film my desk, so dimming mustn't show as banding on camera, and all 15 should match.

USB is the only power. Fully lit I think it passes 500 mA, so it should check what the port offers and dim if needed.

Processor's your call; I can write C.
