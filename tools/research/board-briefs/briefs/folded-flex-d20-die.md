# D20 that lights up the face you rolled

Roll this twenty-sided die, the top face glows, and the number appears on a phone over Bluetooth. It is a student project for tabletop games. We demo in eleven weeks with money for two spins, so a dull circuit that works beats a clever one.

The electronics are one flexible board cut as the flat pattern of an icosahedron, folded around the battery and cast in clear resin. The finished die is 22 mm across opposite faces with about 1 mm of resin over the board, so each triangle is about 13 mm on a side and the flat shape roughly 75 x 35 mm. Extra flaps that tuck inside are fine. Which net you use is up to you, but power and LED data have to squeeze across the folds, and some faces sit at the end of a long chain. Each fold bends about 42 degrees, once, then is frozen in resin.

**What goes in it**
- One RGB LED per face, pointing outward near the middle of the triangle, any face in any colour. Firmware will keep the total under 60 mA.
- An accelerometer that can tell which face is up and wake everything when the die is picked up.
- A Bluetooth LE chip from Nordic's nRF52 family, which our firmware person knows. Check the package against the small triangles and against what a flex process can route. We need 5 m to a phone on the same table.
- A protected lithium-polymer pouch, about 5 x 10 x 12 mm and 40 mAh, with wire leads, in the centre.
- Wireless charging at 20 to 40 mA. Not Qi: others tried it at this size and chargers give up because so little of the power arrives. We'll make a simple cradle that is always on. You choose the coil in the die, wound or printed, and tell us the frequency and which face goes down.

**Battery life.** One evening is four hours connected and 150 rolls with five seconds of light each. After that it should survive two months in a drawer, so total sleep current must be under 10 µA. Addressable LEDs often draw a few tenths of a milliamp each while dark; twenty of those would empty our cell overnight. Blue must still look right with the cell at 3.4 V.

**What worries me.** Flat on the bench everything will look fine. Folded, the antenna ends up a few millimetres from a metal-skinned battery, the charging coil and the copper of other faces, with resin shifting its tuning. The coil suffers too, since the pouch and large copper areas soak up its field and get warm. Design for the folded state, and sketch which face ends up opposite which. And because the cradle is dumb, coil voltage can climb a lot when the cell is full or the die sits perfectly.

Once cast, nothing can be repaired. We need to program and test it flat, then again folded, through contacts on a tab we snip off before casting. Afterwards it takes firmware over the air and must recover by itself from a flat battery on the cradle.

It has to roll fairly. We'll float finished dice in heavy sugar syrup to look for a favourite face, so spread the weight.

Two copper layers, plain flex with no rigid sections, parts on both sides OK. Cradle, app and mould are our job.
