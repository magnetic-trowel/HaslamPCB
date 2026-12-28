# Infrared remote checker for the repair café

You know the remotes that turn up at our repair café in carrier bags. Half are fine, half have worn button contacts, and we're still waving them at a phone camera to see whether the LED flickers. A flicker tells you nothing about what's being sent. Let's make a proper checker.

Put it on the counter, point any remote at it, press a button. A small display shows:

- whether anything is being sent, and how strong it is as a bar, so a tired LED stands out next to a good one held at the same distance
- the carrier frequency, anywhere from 30 to 60 kHz, to within 0.5 kHz so that 36 and 38 don't get mixed up
- the code if it's a common type, or else just "same as last" or "different", which catches two buttons shorted together

Some Philips-style remotes flip a bit on every press, so don't let it call that a different button.

The obvious part, the three-legged receiver from every TV, is no good here. Each is tuned to one frequency and strips the carrier off before you see it. We need the raw signal, carrier and all, and that's the fun bit. A remote held at 5 cm is about 400 times brighter than the same one at a metre, and both should read the same frequency and code. Meanwhile the hall has fluorescent tubes, dimmed LED lamps and a sunny window. The light from those can easily be bigger than the remote, and some electronic ballasts flicker at tens of kilohertz. With no remote around it should say "nothing", not guess.

It runs on two AA cells, which should last a year of Saturdays. People will forget to switch it off, so it goes to sleep after two minutes and then uses under 10 µA. One button wakes it.

I'll print a case. Keep the board under 80 x 50 mm, with the light sensor looking out of one short edge and the display and button on top. The display's supply and data lines will sit a few centimetres from an input measuring fractions of a microamp, so watch that. Pick whatever microcontroller you like.
