# Village well level logger that writes to a USB stick

In each of our village wells a sealed length of plastic pipe hangs from a strain-gauge load cell, and it weighs less as the water rises. I need the board that weighs it every hour and keeps the record.

The caretaker swaps an ordinary full-size USB stick every few months and posts it to us, so it must hold a plain dated text file. No radio, no app.

The load cell is a 350 ohm bridge rated 2 mV per volt, and 6 m of water moves it by about 1. I want 2 cm resolution, with drift under 5 cm between a cold night and a hot noon, 0 to 50 °C.

It runs on one 9 V alkaline, because that's what the shop sells, and must last two years. My old logger died on this. The stick takes up to 200 mA for several seconds, a tired 9 V collapses, and files got scrambled. Writing once a day is plenty, but no reading may be lost if the stick is missing, full or pulled out mid-write, or while the battery is changed.

Everything slides into a capped 35 mm bore pipe on the wellhead, battery and stick included, so the board can be 30 mm wide at most. It gets damp. Add a write-now button and a light to confirm.
