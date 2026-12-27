# A 0-10 V dimmer output that doesn't care which kind of panel it gets

You know those flat LED ceiling panels with a purple and a grey wire next to the mains ones? The pair is a dimming input, and I want to run it from an ESP32 for the workshop and my sister's café. The annoying part is that "0-10 V" means two opposite things. Some panels just listen, and the controller has to supply the voltage. Others push out a little current themselves and expect the controller to pull the pair down.

So I'd like a small board with two channels, one per room, each happy with either sort, with no switch or jumper to set. If I ask for 6 V, there should be 6 V on the wires whether the current is going out or coming in.

**The numbers I've worked out**

- Up to ten panels in parallel per channel. The ones that push current are allowed up to 2 mA each, so a channel must swallow 20 mA. The listeners hardly draw anything; 10 mA of drive is plenty.
- Anywhere from 0 to 10 V, right to within 0.1 V. At the bottom it can be 0.3 V with all 20 mA coming in, since the panels are at minimum by then.
- It has to be a proper steady voltage. Plenty of these panels read the pair badly if you feed them PWM, and you get steps or flicker, so I'd like under 20 mV of ripple. A fifth of a second to reach a new level is fine.
- Up to 50 m of cable, plus whatever capacitors the panel makers put across their inputs. It mustn't start oscillating because I added panel number seven.

**The ESP32 side**

That's a separate board, 3.3 V logic. It can give me PWM or I2C, so use whichever makes your life easier. It also has 5 V to spare, up to 200 mA, and your board should live off that alone.

**Keeping it safe**

The control pair often shares a conduit with 230 V, and I've no idea how well each panel insulates its own dimming wires. So both channels need reinforced insulation from the ESP32 side, good for 300 V mains, and that includes the little supply that powers them. The two rooms should also be separate from each other, because I don't want to join two lots of panels through my board.

Someone will also swap purple and grey, or short them, for a whole weekend. Neither should break anything.

**When things go wrong, lights on**

If the ESP32 resets, or its control signal stops or comes loose, I want both channels to go to 10 V. If my board loses power altogether, the panels that push current should go to full by themselves, just as they do with a cut wire. That one's sneaky: a dead output stage can still drag the pair down through its own innards. The listening kind will go dark with no board power, and I can live with that.

It'll sit in a plastic enclosure beside the ESP32, somewhere up to 50 °C above a ceiling. Two layers, screw terminals for the pairs, and a pin header for the controller. Roughly matchbox size would be lovely, but not if it squeezes the insulation.

I don't need mains switching on this board, or DALI, or a radio.
