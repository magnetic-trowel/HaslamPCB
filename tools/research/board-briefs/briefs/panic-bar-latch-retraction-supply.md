# Power board for electric latch retraction on a pair of doors

Electrified panic bars on the double doors of shops and small theatres always open from inside by pushing. As the locksmith, I need the electric side: pulling the latch back so the doors swing freely, either for one visitor or for a whole evening.

The awkward thing is their appetite. Each takes up to 15 A at 24 V for as long as 300 ms while the latch is pulled, then sits happily at 5 V and about 0.37 A for the rest of the day. I want one board, in a steel wall cabinet, that runs two doors.

The cabinet already holds a certified 24 V DC, 2 A supply, so there is no mains on this board. It also holds two 12 V, 7 Ah sealed lead-acid batteries in series. They are always fitted, and I expect the pull to come mostly from them. The board has to charge them, at 650 mA or less, and keep them healthy for years on float.

**On the terminals**

| Connection | What it needs |
|---|---|
| Two bars | 24 V pull, 100 to 300 ms selectable, then 5 V hold; wire up to 10 AWG |
| Two door requests | dry contacts, closed to open the door; may stay closed all day |
| Fire alarm | dry contact, normally closed, opens on alarm |
| Card reader and keypad | 12 V regulated, 0.5 A, always on |
| Two door-operator contacts | dry, 30 V 1 A, 1 s closure, starting 0.5 s after the latch is pulled |
| Trouble contact | dry, 30 V 1 A, for the alarm panel |

The run to a bar can be 30 m, with up to 0.25 ohm of wire there and back. That is nearly 4 V gone at 15 A, and the bars I use want 20 V at the board as a minimum. Please don't lose more than half a volt between battery and door terminals. If both doors are asked for together, pull one and then the other, never both at once. The changeover from pull to hold must not dip, because the latch drops and the customer hears it. The reader must not notice either: on my last installation it rebooted every time the second door fired.

When the fire contact opens, both bars must be let go by hardware, whatever the processor is doing. I want the voltage at the bar gone within 50 ms, stored energy included. The doors stay latched until the alarm clears and somebody makes a fresh request. A broken alarm wire counts as an alarm.

If the mains fails I want four hours with both doors held and the reader running, then a clean shutdown before the batteries are ruined. If a battery is missing or tired, signal trouble rather than attempt a pull.

I will at some point pinch a door cable in a frame or connect a battery backwards. Neither should cost me the board; those batteries can push hundreds of amps into a short. A light per door that distinguishes pulled, open circuit and shorted would save me ladder work.

It lives indoors, 0 to 49 °C, with no fan. How you make the hold voltage, switch the pull and charge is up to you.
