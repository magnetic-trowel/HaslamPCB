# End board for 5 V pixel strip, with a XIAO on top

Customers switch their shelf and stair lights off on the phone and think they're off. They aren't. What I fit is mostly 5 V addressable strip of the WS2812B sort, five metres and 300 pixels a run, and every pixel still draws about 1 mA when dark, so that's 1.5 W all day, every day.

I want a small board for the end of the strip, with a Seeed XIAO ESP32C6 plugged into it. 5 V supply in on screw terminals, strip out on three more: plus, data and minus. When the light goes off, the board cuts the plus to the strip. The XIAO stays on so the phone can wake it. Apart from the XIAO, the board should draw under 100 µA in that state.

**Current.** 6 A for hours. The software holds it to that, but software goes wrong, so fit a fuse. Lose no more than 150 mV between supply and strip terminals, because the far end goes pink soon enough as it is.

**Switching on.** The strip has its own capacitors, and I often add 1000 µF at the end. When I tried a bare transistor, the supply dipped and the XIAO restarted, which put the light off again. It should come up gently, in under 100 ms.

**Data.** The XIAO gives 3.3 V and the strip wants 3.5 V or more. Whatever drives it must never push into the data wire while the strip has no power, whatever the software is doing. That kills the first pixel. If the XIAO is resetting or unplugged, the strip stays off.

**On site.** I'll plug a laptop into the XIAO with the strip connected and the 5 V supply on or off. The laptop mustn't end up running the strip, and the supply mustn't push back into the laptop. I'll also get plus and minus the wrong way round once a year.

It goes in a plastic end box, so 22 mm wide at most and 60 mm long, supply at one end and strip at the other, terminals good for 1.5 mm² wire. No air, up to 40 °C in there. Leave the USB socket reachable and give the XIAO's aerial some room.
