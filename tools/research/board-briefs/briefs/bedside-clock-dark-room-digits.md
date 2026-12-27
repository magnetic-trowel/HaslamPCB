# Bedside clock that goes properly dark

Every clock I've bought still lights the ceiling on its "dim" setting, and I'm tired of putting a sock over it. I want four plain red digits I can read across the room at noon, and which at 3 am are just visible to eyes that have been in the dark for hours.

**Display**
- Four seven-segment digits about 14 mm high, with a colon.
- Brightness follows the room by itself over at least 1000:1. Bright end: a sunny bedroom. Dark end: curtains closed, well under 1 lux.
- The fade must look smooth. No visible steps, least of all near the bottom, and no flicker when I glance past it.
- Segments that should be off are really off. A faint ghost of an 8 doesn't matter at noon but is obvious at night.
- When someone puts the bedside lamp on, it should catch up in a second or two, without hunting.

**Light sensor**
- It has to look out through the same dark red window as the digits; I don't want a second hole in the case. It must not mistake the display's own light for the room.

**Timekeeping**
- Within a minute over three months, at normal room temperatures.
- If the power goes, it keeps time for at least 24 hours with the display off. No coin cell or other battery I'd have to replace.
- No Wi-Fi, no radio, no app.

**Power and controls**
- USB-C, 5 V, from any old phone charger, 500 mA at most with every segment lit.
- Three buttons on the top edge: hour, minute, and one that steps the automatic brightness through a few levels.
- No other lights anywhere on the board. No whine either: it will be 40 cm from my ear.

The board stands upright right behind the window, digits on the front, in a wooden case I'm making myself. About 100 x 45 mm would suit me, and the cable should leave at the back or a lower corner. I can solder. The choice of microcontroller, clock chip and way of driving the digits is yours, but I'd like to be able to reprogram it over a small header or the USB socket.
