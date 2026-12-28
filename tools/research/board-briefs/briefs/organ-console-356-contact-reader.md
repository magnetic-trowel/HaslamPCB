# Contact reader for a 1930s pipe organ console

The key contacts in our church organ are the original ones: silver wires wiping on bus bars, ninety years old and black. The last electronic reader fitted to it sensed them at 5 V and a fraction of a milliamp. Notes went missing every damp Sunday, and one mis-plugged cable killed a third of it. I want one board that replaces it without rewiring a single key.

It has to read 356 contacts: four keyboards of 61 notes, 32 pedals and 80 stop tabs. Each is a single wire, up to 5 m long, unscreened and laced into a loom with all the others. The bus bars run from the organ's 12 to 15 V DC supply. Some divisions put the positive on the bar, others the negative, and I only find out which when I open the panel, so polarity must be selectable for each keyboard, for the pedals and for each group of 16 tabs.

Tarnished silver needs real voltage and current before it conducts. I want the full bus voltage across the open contact and around 10 mA through it when it closes. Do that continuously with everything down and you have 3.6 A and about 50 W of heat in a wooden box, which I won't have. Keep the board's total draw under 1 A at any instant, whatever the organist does with both forearms.

Every contact should be read once a millisecond so a chord lands together. A contact that scrapes on the way down must give one note, not three.

Outputs:

- RS-485 to the pipe chamber, 30 m away, isolated, sending the complete contact state every 2 ms at 500 kbit/s.
- An ordinary 5-pin MIDI OUT for an electronic voice unit.
- USB for set-up, firmware and MIDI to a laptop. The laptop must not end up joined to the organ's supply.

Power comes from the organ's own rectifier, 10 to 17 V with heavy ripple. Some old windchest magnets are still wired to the same contacts, about 100 ohms each, with no diodes across them. When a key lifts, that wire kicks hard, and it does so right beside sixty quiet ones. The reader must neither be harmed nor see phantom notes on the neighbours.

Assume that someone will plug a keyboard cable in one position off, or into the wrong socket, with the power on. Nothing may fail: any contact pin can meet the supply of either polarity for as long as it takes to notice.

I repair things on my knees with a torch. So: pluggable connectors, one set per keyboard, labelled with note numbers; a light per division showing a contact is closed; protection parts big enough to replace with an ordinary iron; and a few spare inputs in every group. Through-hole is welcome wherever it helps, though the logic can be surface mount.

The shelf behind the music desk takes 320 x 220 mm. Cables arrive from both sides. The building goes from 2 °C to 35 °C and gets condensation when the heating comes on. Two layers if it can be done.

The processor, the scanning scheme and how the inputs are grouped are your decision. The magnet drivers in the chamber are a separate job.
