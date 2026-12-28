# Water-leak cable monitor that tells us how many metres along to look

Last spring three of us moved shelves for two hours while water dripped behind the fourth. Our history club's archive is in a school basement, about 150 m of wall with boxes stacked against most of it, and the present alarm says "water" and nothing else.

I want to lay one run of water-sensing cable round the walls and have a box that says "wet at 87 m". The cable is the common four-conductor kind: two bare sensing wires of about 13 ohms per metre and two insulated wires that come back from the far end, where all four are joined in pairs by an end plug. Water bridges the sensing wires. A puddle may be 1 kilohm, a damp patch 200 kilohms, and I want an alarm for either. For anything up to 100 kilohms, place it within 1.5 m on a full 150 m run. With several wet spots, simply warn that the position is doubtful.

It should also tell apart a broken or unplugged cable and one that is slowly getting dirty. The pupils mop near it, and minerals left behind look like a faint leak.

Be careful with the measuring signal. Steady DC plates the wires and ruins the cable, so the average must be zero. And at 100 kilohms, one metre is worth only a fraction of a millivolt, on 150 m of unshielded wire running beside mains wiring and picking up every thunderstorm. The input must survive that, but protection parts that leak even a fraction of a microamp will move the puddle.

Outputs are a changeover relay for the school's alarm panel, 24 V at 1 A, which must signal trouble if our box loses power or crashes, and isolated Modbus RTU over RS-485 to the caretaker's system, 200 m away. I also want the metres shown on the box, plus a buzzer with a silence button.

Power is 24 V DC, 18 to 30 V, from the panel; stay under 3 W. It goes in a DIN-rail case, cable terminals along one side and everything else opposite. A reading every ten seconds is plenty. Choice of processor, display and measuring method is yours.
