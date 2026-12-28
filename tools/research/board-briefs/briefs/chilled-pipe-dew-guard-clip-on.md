# Clip-on dew guard for a chilled ceiling pipe

Straps to the cold supply pipe of a radiant cooling ceiling and stops the zone valve before the pipe starts to drip. Installers fit one per zone, in a ceiling void nobody opens for years. No microcontroller, no adjustment on site.

**Sensing**
- The moisture sensor is a copper pattern on the board itself. No separate humidity element to go out of production.
- It opens the valve circuit when the air at the sensing surface reaches 93 % relative humidity, give or take 4, and closes again about 5 % lower.
- At 93 % the surface is only about 1 °C above the dew point, so the sensing face must stay within 0.5 °C of the pipe, typically 17 °C in a 26 °C room.
- Ignore anything shorter than about 20 seconds, and don't chatter.

**Electrical**
- Supply is the valve's own 24 V, AC or DC, ±20 %, either polarity.
- The contact is in series with the valve: thermal actuators, up to 1 A for the first seconds, on AC or DC.
- Loss of supply or a broken track to the sensor must leave the valve closed.
- Three screw or push-in terminals for 1.5 mm² wire: supply, common, switched valve.
- Draw no more than 10 mA from a DC supply. One LED shows healthy or tripped.

**Mechanical**
- For pipes of 15 to 28 mm outside diameter, held by a cable tie. A shaped metal saddle or soft pad in between is fine. Board no larger than 70 x 25 mm.
- Terminals go at the end away from the sensor. Two layers preferred.

**What will catch you out**
- The regulator and the contact make heat a few centimetres from a surface that has to match the pipe. A warm sensor reads dry while the pipe is dripping.
- The first film of moisture is megohms, and steady DC across it will eat the copper pattern. The pipe is bare, earthed metal, and one side of the 24 V may be earthed too.
- The electronics may be coated; the sensor can't be, at least not with anything that keeps vapour out.

Detection method and contact type are open.
