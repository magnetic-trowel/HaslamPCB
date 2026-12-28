# Three-channel geophone digitiser for buried seismic vaults

Two things hold back the hobby-grade stations in our volunteer earthquake network around a volcano. Their clock comes from the network and is only good to about 10 ms, and on quiet nights we record the electronics instead of the hill. We'd like one digitiser board that fixes both and is simple enough to build twenty of.

## Where it lives

In a sealed plastic drum, a metre underground, bolted to a concrete pad next to three geophones. It is always damp, and anywhere from -10 to 40 °C. Nobody visits for months. A hut up to 40 m away has a 12 V solar battery and a radio router.

## What plugs in

- **Three geophones** (vertical, north, east), each on its own shielded pair no longer than 2 m. They are passive 4.5 Hz moving-coil elements, about 375 ohm, giving roughly 28 V per m/s. Each needs a load resistor for damping, and we use two makes, so it has to be easy to change.
- **One Cat5e cable to the hut.** 100 Mbit Ethernet on two pairs, battery power on the two spare pairs. This is not standard PoE: the battery can be anywhere from 10.5 to 15 V, and a few sites use 24 V, so please design for 9 to 30 V at the board and survive reversed polarity.
- **A GNSS antenna** outside the vault, active, 3.3 V, up to 30 mA, on 10 m of coax to an SMA.
- **A microSD card** that keeps two weeks of data for when the radio link is down.
- A console port for whoever is kneeling in the mud with a laptop.

Everything runs from a small solar panel, so the whole station should average 1.5 W or less, antenna included.

## What good data means to us

Each channel is sampled at 250 samples per second, continuously, all three at the same instant (10 µs between channels is plenty). With a geophone and its damping resistor connected, I'd like the input-referred noise to be below 100 nV rms from 1 to 100 Hz. That is around 5 nm/s of ground velocity in the flat part of the response. Below 4.5 Hz the geophone's output falls away and we correct for it in software, which multiplies any slow wander in the electronics. We analyse down to 0.1 Hz, so drift and low-frequency noise really count.

At the other end, a decent local earthquake can move the pad at 30 mm/s, more than half a volt at the input. The two extremes don't have to fit in one gain setting; we can set gain per station in software.

Every sample must be traceable to UTC within 100 µs while the receiver has a fix, and within 1 ms after an hour without one. Whether you steer the sampling clock or let it run and measure it against the receiver is up to you, as long as the time spacing in the final data is even and there are no jumps when the fix comes back.

I'd also like the board to be able to put a small known step into each coil on command. The response tells us whether the geophone is alive and correctly damped without a drive up the mountain.

## The part that worries me

The GNSS receiver works to a one-second beat, Ethernet packets leave every second or so, and the SD card draws a gulp of current whenever it writes. All of that lands in the band we care about. We stack weeks of records to look for tiny repeating signals, and stacking pulls out anything periodic, including our own electronics. Please aim for nothing visible above 10 nV at 1 Hz or its harmonics after a day of stacking with the inputs terminated.

The second worry is heat. At this level any junction of two metals is a thermometer, and air drifting past it looks like long-period ground motion. We'll put a foam cover on the input section if you leave us room and tell us where it goes.

The third is lightning. The Ethernet cable and the antenna coax both come from outside, and the vault earth and the hut earth can be hundreds of volts apart for a moment. We accept losing a board to a direct strike, but not to every storm in the valley. Remember that whatever protects the geophone inputs adds noise and leakage too.

## Firmware

We have streaming firmware for STM32 parts with a built-in Ethernet MAC, and staying in that family would save us months. It buffers about 30 seconds of data in RAM, and must restart by itself if it hangs.

## Up to you

Converter, input stage, supplies, isolation and board size are your choice. Four layers is fine. The drum takes anything up to 160 x 100 mm. I'd like the geophone terminals at one end and the hut cable, antenna and card at the other. No display and no Wi-Fi.
