# Compressor drive for a milk cooler that runs from a solar panel with no battery

A dairy co-op's collection point has no grid, and one 15 litre can of evening milk has to stay cold there until morning. During the day a small compressor freezes a jacket of water; at night the ice does the cooling. The last cooler there died with its battery, so nothing in this box may need replacing within ten years. We are students with four months, one field trip and money for two board revisions, about 60 euros of parts each.

The compressor is bought: a Secop BD50F, hermetic, brushless, three pins, no position sensor. We're replacing the maker's controller, which takes a voltage dip for a flat battery and cuts out at 10.4 V. The datasheet gives 1.8 ohm winding resistance, 2,000 to 3,500 rpm, and 45 to 100 W depending on speed and evaporator temperature. It doesn't give the generated voltage. But 90 W at 18 V means 5 A, with 45 W lost in that resistance, so we doubt panel voltage is enough. Until we've measured it, assume the motor may want 40 V. Don't run it slower than 2,000 rpm for long, since its oil pump depends on speed.

The panel is a 36-cell type, 150 W, best at about 18 V and 8 A, 22 V open circuit and up to 25 V on a cold morning. It hangs on 6 m of cable.

Starting worries us most. On the bench, with settled pressures, it took around 100 W for half a second, so about 50 J. We want to begin work when the sun offers 50 W, so roughly half has to come from capacitors. A failed start flattens the bank, so the drive must notice a stalled rotor within a fraction of a second. It then has to wait until the pressures have equalised, five minutes at least, before trying again. The same applies after any stop, even if the electronics lost power and forgot. Capacitor type and bank voltage are open, but remember the ten years. If the bank won't fit the board, give us terminals.

Once running, speed should follow the sun. More speed means more cold, until the panel tips past its knee and the voltage collapses, and then we're back to a cold start. Below full speed, we'd like to use at least 90 % of what the panel can give in steady sun, and to ride through a cloud by slowing down. If there isn't enough for 2,000 rpm, stop on purpose while there's still charge to stop tidily.

At low speed the motor's own voltage is small, right beside a bridge switching up to 10 A. Our breadboard lost the rotor at exactly that point. Too much phase current can also weaken the magnets inside a welded can, so please limit it in hardware as well as code.

Three thermistors on 2 m leads: two in the ice jacket, one in the milk. Stop when the ice is full, and never let the milk freeze. A few status lights and a serial header are enough.

Losses in the drive should stay under 8 W at 90 W. The cabinet has no fan, reaches 55 °C and gets damp and dusty. Somebody will connect the panel backwards, and somebody will open the lid on a charged bank. Pick any microcontroller with free tools.
