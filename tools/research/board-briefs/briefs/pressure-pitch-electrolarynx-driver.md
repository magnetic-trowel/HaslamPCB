# Hand-held voice buzzer with a squeeze-for-pitch button

My brother lost his voice box to cancer and talks with one of those buzzers you press against the neck. It does the job, but it hums on one note like a fridge, and on the phone people think he's a machine. I'm a machinist, so I've turned up a new body for one, and I need the board that goes inside.

The buzzing part is a coil that throws a small hammer against a plastic cap. It measures 4 ohms and about 0.3 mH. It wants a sharp kick once per cycle, not a smooth tone like a loudspeaker. On the bench a kick of half a millisecond at 1.5 amps was right for normal talking, and 2 amps for a full millisecond was the most he'd use in a noisy pub. I'd like the strength and length of the kick to be set in software, and the coil brought to rest quickly afterwards so the hammer doesn't rattle.

He works it with one thumb. A light touch, around 1 newton, starts the sound at his resting pitch. Pressing harder, up to about 8 newtons, bends the pitch up smoothly. Set-up should allow any range between 60 and 250 kicks a second, with the loudest setting only needing to work up to 120. Buzzing has to begin within 10 milliseconds of the touch, or the first consonant is lost. The button is a plunger through the tube wall that presses straight down on the board. What it presses on is your choice.

Here is what beat the fellow who tried this before. Each kick pulled the battery down, the thumb reading moved with it, and the pitch warbled. Held at steady pressure, one cycle should match the next within 1 percent.

He also needs:

- a small thumbwheel or a pair of buttons for loudness;
- a low-battery sign he can feel or hear without looking, well before it quits;
- a USB-C socket for charging from any phone charger, and he must be able to talk while it's plugged in;
- new settings loaded through that same socket.

The battery is a single 14500 lithium cell of about 800 mAh in a holder off the board. A day's talking adds up to around two and a half hours of actual buzzing, mostly at the normal level, and I want that with some left over once the cell has aged. It has to work at -5 °C, when small cells go weak. There's no separate power switch, and after three months in a drawer it should still start.

Letting go must stop the sound, always, even if the program has locked up. In the same way, no fault in the program should be able to leave current sitting in the coil. It would get hot enough to burn, and it's held against skin over scar tissue that doesn't feel much.

The tube is 32 mm inside, with the cell lying along the bottom. That leaves room for a board 22 mm wide and up to 95 mm long, with parts no taller than 6 mm above and 4 mm below. The coil's two wires come off one end and the USB socket sits at the other. The thumb button lands about a third of the way back from the coil end. Breath and rain get in, so assume damp.

Pick whatever processor you like. No wireless.
