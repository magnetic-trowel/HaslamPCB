# A little below zero for the logger amplifiers

The data loggers on our pumps read tank level and pressure through op-amps that run from a single 5 V supply. Near empty, the amplifiers can't pull their outputs down to 0 V, so the last hundred millivolts are bent or missing. I want a stamp-sized module I can solder into each logger to put the amplifiers' negative pin slightly below ground.

It takes the logger's own supply, 3 to 5.25 V, and makes about -0.23 V at anything from nothing to 20 mA. The amplifiers are rated 5.5 V across their supply pins, so with 5.25 V on top the output must never go deeper than -0.25 V. Shallower than -0.15 V and it stops being useful.

The catch is noise. These same amplifiers feed a 16-bit converter with a 5 V range, where one count is 76 microvolts. Switching hash from the module lands in the readings I'm trying to rescue. I'd like less than 1 mV peak to peak on the output at full load.

Some loggers run on batteries, so under 200 microamps at no load, please. They also power up many times a day, and the amplifiers' negative pin mustn't get pushed noticeably above ground while the module is starting.

No bigger than 20 x 15 mm, with edge pads at 2.54 mm pitch so it can sit flat or take header pins. Nothing on the underside.
