# Tide gauge that hears satellites bounce off the harbour

Anything we put in the water of our small harbour gets fouled or hit, so the next tide gauge stays dry: a GNSS antenna turned on its side on the quay rail, 3 to 8 m above the water. Each low satellite arrives twice, once direct and once off the surface, and the two beat together. The office software turns the speed of that ripple into water height. I'm after 5 cm.

The board goes in a sealed plastic box on the same post. It has to:

- take the outside antenna on 5 m of coax and feed the antenna's amplifier (3.3 V, up to 25 mA)
- record signal strength for every satellite in view, GPS plus at least two other systems, once a second with the time, all day
- keep 60 days of records on board, and send the day's file, about 2 MB, over LTE-M once a day. The LTE antenna sits on the lid
- give me a laptop service port, and a light that says it is working before I climb down.

Power is a 10 W "12 V" solar panel, up to 25 V on a cold bright morning, and a 12.8 V, 7 Ah lithium iron phosphate battery in the box. It must ride out two weeks of no sun, so the whole thing can average 0.2 W at most. The box sees -15 to 50 °C, and that battery must not be charged below freezing. Someone will wire panel or battery backwards.

The awkward part: position is no use to me; the wobble in signal strength is the measurement. Receivers report it in whole decibels, so the software averages a lot of readings to dig the ripple out. If the antenna supply shifts, the charger hashes up the band, or the receiver's front end changes gain partway through a pass, I get a tide that isn't there. There is nearly always a pass going, so keep the LTE bursts short and mark them in the record.

The antenna is in the open on a metal rail: expect static and nearby lightning. Salt air gets in whenever I open the lid.

Receiver, modem, processor and charger are your choice.
