# Test-post unit for coupon instant-off readings on buried pipelines

**Background.** Our customers protect buried steel pipe with impressed current. To prove it works, a technician drives to each test post and measures the pipe against a buried copper/copper-sulphate electrode. While current flows, that reading includes a voltage drop in the soil and flatters the result. The accepted remedy is a coupon: a small piece of bare steel buried beside the pipe and bonded to it. Disconnect it for a moment, and its potential just after the break is the honest number. The post should do this daily and send it in.

**Connections.** Four screw terminals for leads of up to 5 m: pipe bond, pipe sense, coupon and reference electrode. A small antenna goes in the plastic post cap. SIM on board.

**The measurement.** The coupon is 10 cm² of steel.

| Quantity | Range | Wanted |
|---|---|---|
| Pipe and coupon potential, DC | ±10 V | 1 mV resolution, 5 mV total error |
| Induced AC on the pipe, 50 or 60 Hz | up to 50 V RMS | 2 % |
| Coupon current, DC | ±20 mA | 10 µA |
| Coupon current, AC | up to 150 mA RMS | 2 % |

DC accuracy must hold with the full AC present. Once the coupon is open it still picks up mains-frequency gradients from the soil, so allow for 2 V RMS on top of a reading near -1 V.

Timing is the heart of it. The first few milliseconds after the break are a spike and mean nothing. After that the steel starts to depolarise, sometimes noticeably within 100 ms, sometimes only after seconds. We need one trustworthy value from inside that first 100 ms, plus the decay curve for the following two seconds for our corrosion engineer. The coupon must then be reconnected. While it is connected, the unit should add no more than 1 ohm between coupon and pipe.

If the battery dies, the firmware hangs or the electronics are destroyed, the coupon should be found connected to the pipe.

**The awkward input.** A reference electrode in dry ground can look like 100 kilohm. A 10 megohm meter input already reads 1 % low. The same electrode turns 10 nA of leakage into a 1 mV error, and leakage in protection parts climbs steeply in a post that sits at 60 °C in summer. Yet lightning does come down the pipe, and all four terminals need real surge protection. Our own prototype failed on that conflict. Note also that 50 V RMS is present across the open coupon switch every single day, and whatever protects it must not conduct then.

**Radio and battery.** NB-IoT in the 800/900 MHz bands, one report a day of a few kilobytes. We expect five years from one D-size 3.6 V lithium thionyl chloride cell, nominally 19 Ah, planning on 14 Ah. Those cells hate bursts: ours sags badly above about 100 mA. Poor coverage at some sites will stretch a session to several minutes.

**Housing.** The board slides into a 100 mm plastic post, so 80 mm wide at most and up to 160 mm long, terminals at the bottom, antenna at the top. -30 to 60 °C, condensing at night; we will coat it. There is no earth rod, only the four wires.

Synchronising with the rectifiers is out of scope.
