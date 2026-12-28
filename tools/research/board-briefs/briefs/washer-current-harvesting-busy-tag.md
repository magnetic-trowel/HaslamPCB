# Self-powered busy tag for laundromat washers

A laundromat owner wants a live map of free washers. The machines are leased, so nobody may open them, and nobody wants to change batteries. Each tag has to live on what a clip-on current transformer gives it, and use the same transformer to tell what the machine is doing.

The transformer is chosen: an SCT-013-000 split core, 2000:1, with its 1 m lead and 3.5 mm plug. An electrician is making adapter leads with the live conductor brought out separately. No mains reaches the board.

The machines are 120 V, 60 Hz. Expect under 60 mA in standby, 2 to 4 A while tumbling, with pauses of 10 to 15 s as the drum reverses, and 5 to 8 A in spin. Motor starts reach 40 A for half a second.

At 2 A don't count on more than a milliwatt from this core, and only into the right load. In standby it gives essentially nothing. At a motor start it is a current source that insists on being heard. The suppressor inside it shouldn't be your only protection for ten years of that.

The tag should:

- start from completely empty and send its first report within three minutes of the drum first turning;
- then send a Bluetooth LE advertisement at least once a minute with its ID and idle, washing or spinning;
- keep reporting for five minutes after the current stops, so a soak is not mistaken for a finished load. After that, silence means free.

It needs true enough current readings to separate the states: 10 % from 1 to 10 A. The harvester loads the same winding, so work out how to measure without the harvesting changing the answer.

The receiver is a small computer up to 15 m away, past a row of steel cabinets. The tag sits on the wall behind the machines in a plastic box no bigger than 70 x 45 x 25 mm, in warm, damp, linty air up to 45 °C. The antenna must be on the board. Capacitors are fine; batteries aren't.

I must be able to program and test it without a washer. The rest is yours.
