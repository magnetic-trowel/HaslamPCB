# TFT replacement board for a 10.4 inch electroluminescent panel

Hi,

The Planar EL640.480-AM8, an amber 640 x 480 electroluminescent panel, is going dim in the late-nineties machine tools and hospital carts we service, and nobody makes it. I'd like a board that sits behind a modern TFT, plugs into the original cable, and lets the machine carry on. We'd fit perhaps fifty a year, on site, and we can't touch the machine's software.

## What the machine sends

One 20-pin, 2 mm pitch connector carries everything, on up to 600 mm of ribbon. Your board needs the same male header the old panel had:

- 1 UD1, 2 UD0, 3 UD3, 4 UD2 (upper half of the screen)
- 5 LD1, 6 LD0, 7 LD3, 8 LD2 (lower half)
- 9 pixel clock, 11 line pulse, 13 frame pulse
- 10, 12, 14, 15, 16 ground
- 17, 18 +5 V
- 19, 20 display supply

It's a dual-scan format: each clock brings four pixels for the top half and four for the bottom half, one bit each, with rows 1 and 241 arriving together and bit 3 the leftmost pixel. The clock runs up to 6.5 MHz and lines come no faster than every 34.5 µs. The frame rate is anything up to 120 Hz depending on the machine, and there may be no clock at all between lines or frames. Signals are 5 V CMOS (the old panel wanted 3.7 V for a high and 0.9 V for a low), with motor-drive noise on top. One false clock edge shifts a whole line sideways.

Some machines fake up to five grey levels by flashing pixels on and off over successive frames. If you simply grab every other frame for a 60 Hz TFT, those greys will crawl or vanish, so please combine frames sensibly.

## The new panel

We've picked the Innolux G104V1-T03, because its active area matches the old one to a tenth of a millimetre and no scaling is needed. It takes 18-bit parallel colour at CMOS levels on a 31-pin connector, about 25 MHz, with a data-enable signal. It runs on 3.3 V at up to 540 mA. Its LED driver is built in and wants 10.8 to 12.6 V at about 0.5 A, plus an enable and a dimming signal of 20 to 100 % duty.

The panel has strict rules about the order in which logic power, video and backlight come and go, and it can be damaged by being powered without valid video. That includes the time before your logic has loaded its configuration, and somebody pulling the ribbon out while it's running.

The picture should be amber on black, with green and white selectable by jumper or switch. Delay from cable to glass should stay under 100 ms so that jog buttons feel right.

## Power

Everything has to come down the old cable. The old panel was rated for 2 A at 12 V or 1 A at 24 V, and machines of both sorts exist, ±10 %. I'd like one board that takes either without a jumper, since a wrong setting used to kill the old ones. But 13.2 V from a 12 V machine is already too much for the new backlight, and 10.8 V leaves you nothing to drop.

The 5 V line was only ever loaded to 75 mA, so treat it as a signal that the machine is on, not as a supply. It comes up before the display supply, and your inputs mustn't be harmed, or half-power the board, when the signals are live and the main supply isn't. The old panel had no fuse, and I want one on ours.

I'd expect the complete unit to draw under 10 W. Some machines have a dimming pot, 50 kΩ logarithmic, on a separate two-pin 2.54 mm locking header, lower resistance being dimmer. Support it if fitted; otherwise run at full brightness.

## Fitting it in

The old unit was 266 x 192 mm and 15.8 mm deep. The TFT is about 225 x 176 mm and 9.3 mm deep, so behind it there's 6 mm for the board, its parts and insulation. The strips to its left and right, roughly 20 mm wide each, have the full depth for anything tall. We'll make a frame to suit your board. The panel's own cables are short, so your two panel connectors must land near where they come out.

Expect -20 to 60 °C at the board and constant vibration. There's no airflow behind the glass, and heat from your converters goes straight into the TFT.

## Your call, and what I don't need

Choice of FPGA or other logic, frame memory, supplies and input conditioning is yours. We do need a way to update the logic in the workshop, and a built-in test picture when no video is present, because half our callouts turn out to be the cable. Lock onto whatever timing arrives without any setup in the field. No touchscreen, no other panel sizes.

Thanks!
