# Tea timer that lifts the bag out itself

You know how I make tea: bag in, wander off, come back to something you could tan leather with. I've tried timers. The simple ones only step in whole minutes, and they all rely on me hearing the beep. So this one takes the bag out.

It's a little stand next to the mug with an arm on a hobby servo. I hang the string on the arm, turn a knob to anything from 1 to 8 minutes and press the button. The arm lowers the bag gently and the time starts. At zero it lifts the bag clear, gives a short, polite chirp from a small piezo and turns itself off. Pressing the button mid-brew lifts the bag early. Quarter-minute steps on the knob are plenty, and I'd like some light or other to show it's counting.

**The servo.** An ordinary 9 g one on the usual three-pin plug, happy at 4.8 to 6 V. It takes about 1 A for a moment when it starts, and more or less keeps taking it if the arm jams against the mug. That happens right as the timer finishes, off one small cell. My breadboard version reset itself at that exact moment, went back to the beginning and dropped the bag in again. It also gave a twitch every time it was switched on, which with hot tea is not funny. So the arm mustn't move until it's told to, and the lift has to finish even when the battery is getting tired. If the arm is stuck, give up after a couple of seconds and chirp crossly. The arm balances at the top, so the servo needs no power to hold it there.

**Power.** One lithium-polymer cell of about 1000 mAh, charged from USB-C, any charger, 500 mA at most. I'd like two months of three mugs a day per charge, and next to nothing drawn when it's off: under 5 µA. If there isn't enough left to lift the bag, it should refuse to start, not leave me with stewed tea. It should work while it's charging too. The cell will come with its own protection, but please don't rely on that as the only thing between it and trouble.

**The kitchen part.** It lives a few centimetres from a steaming mug, so assume damp air, the odd splash and drips running down the case. The knob, button and USB socket all have to reach the outside, and I'd like the socket on the side away from the mug. The cell shouldn't sit on the warm side either, or on top of anything on the board that heats up while charging.

I'm printing the case, so the board can be whatever shape suits, but under about 60 x 40 mm would keep the stand from looking like a piece of lab equipment. Parts on one side if it works out. I'll write the code; pick any small microcontroller I can program with a cheap cable, and leave me somewhere to plug it in.

No app, no Wi-Fi, no display. How you get from the cell to the servo, and how it switches itself off, are up to you.
