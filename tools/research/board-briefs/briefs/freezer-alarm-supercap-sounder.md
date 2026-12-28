# Round freezer alarm that outlasts its own plug

Labs lose sample freezers when a cleaner unplugs the freezer and its alarm together. This sounder must survive that.

The board is a 49 mm disc behind a 4 ohm, 40 mm speaker, facing a wall plate. It runs from a USB-C 5 V adapter. The freezer's dry contact arrives on up to 10 m of cable: closed means healthy, open means alarm. A push button silences.

On mains it plays stored tones and short spoken messages, about 73 dBA at 1 m, with three light priorities readable across a room. When the 5 V goes, a separate small sounder must run for more than three minutes at 65 dBA or better at 1 m, from a supercapacitor on the board. No batteries: nobody replaces them. The three minutes must still be there after five years of ageing, and the store full within ten minutes of power returning.

The backup must not depend on the processor, the audio amplifier or the main speaker: any may be what failed. A hung processor should also trigger it.

Speaker peaks reach about 0.7 A. They must not reset the logic or drain the reserve. The board should confirm periodically that the speaker is present and working, inaudibly at night. The speaker magnet occupies the middle of one face; behind the other there is 15 mm, and the capacitor is your tallest part.
