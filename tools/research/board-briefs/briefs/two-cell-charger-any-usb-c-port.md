# Charging my robot's two-cell pack from whatever USB-C port is around

Hi! I'm building a small line-following robot for a course. It runs on two 18650 cells in series (3000 mAh, 4.2 V each when full). I'd like a little board that charges the pack from any USB-C socket: phone charger, laptop, library desk.

Lots of ports only do 5 V, so it can't depend on USB-PD. It has to work from plain 5 V.

The part I care about is manners. A USB-C port says how much current it can give, and I only need two speeds. If the port offers 1.5 A or more, take up to 1.5 A. If it offers just the basic amount, or it's an old USB-A charger on an adapter cable, stay at 500 mA. A port can also be weaker than it claims, or the cable long and thin. Then I want it to slow down until the voltage holds, not trip the port or keep restarting.

I'd expect about four hours at the fast speed, and an overnight job of ten hours or more at the slow one. Fine, if no safety timer gives up halfway.

The pack has one three-wire lead: plus, minus and the middle between the cells. The ends are bare, so pick a connector. Please keep the two cells balanced while charging. I can tape a thermistor to the pack, and if it's too cold or too hot, charging should wait. Leaving the pack plugged in with no USB for a month shouldn't drain it noticeably.

The robot is switched off while charging. One light is enough if I can tell charging, full and fault apart.

It'll live in a pencil case, so at most 50 x 30 mm. I'd rather not have to write any code for it.
