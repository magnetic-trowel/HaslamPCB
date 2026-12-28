# New electronics for old electromagnetic flow tubes

Magnetic flow meters in dairies and irrigation schemes tend to die from the top down: the pipe section is perfectly good and the electronics box on it is dead. I want one board that revives them.

The tube has a coil that puts a magnetic field across the pipe and two metal studs that touch the liquid. Liquid moving through the field makes a small voltage between the studs.

The coils I have measured on 15 to 300 mm tubes are between 40 and 62 ohms. They want about 125 mA, held steady, and the direction has to be reversed several times a second, because the studs also act like a poor battery and that false voltage only cancels if the field flips. On a typical 50 mm tube expect about 250 microvolts for each metre per second of flow. The false voltage can be 300 millivolts either way and it wanders. Our mains is 50 Hz and a pump house is full of it, so time the reversals with that in mind.

**What I'm after**

- Within 1 % of reading above 0.5 m/s on that 50 mm tube, after I have calibrated it against a weigh tank. Top of the range is 10 m/s. Five seconds to settle is fine.
- A steady zero when the flow stops.
- Milk, whey, wash water and river water. The cleanest water I meet makes each stud look like about 20 kilohms.
- An empty or half-empty pipe must be flagged, not reported as flow.

**Connections**

- Coil pair, and a screened stud cable with two cores plus the liquid ground. It can be up to 5 m long.
- Power from 24 V DC in the panel, which can sit anywhere from 18 to 30 V.
- 4-20 mA to the plant controller. Its input card powers the loop at 24 V. I need to choose what flow 20 mA stands for, and 0.2 % of span will do.
- A pulse per set volume, no faster than 20 a second, to switch a 24 V counter drawing up to 100 mA.
- A small display and three or four buttons to enter the tube's calibration factor and read flow and total. The total must survive a power cut.

**Where these go wrong**

The liquid is an earth connection you can't take off. It touches the pipe, the pump and the steelwork, and variable speed drives push rubbish through all of it, while the 24 V supply and the controller are earthed at the far end of the yard. If the liquid side is electrically joined to the supply or to either output, current runs along my stud cable screen and the reading shifts. Keep it isolated.

The other trouble is the coil: a big inductor (my meter says a few tenths of a henry) reversing centimetres from an input where 1 % at low flow is just over one microvolt, and it kicks on every reversal. Anything left over from that kick looks like flow, because it repeats in step with the signal and averaging won't remove it.

The board goes in a cast box about 120 x 100 mm inside, -10 to 55 °C, often damp. Pluggable screw terminals, please, with the stud cable entering at the opposite end from the coil and power. Coil drive and digitising are your business. No radio, no mains input.
