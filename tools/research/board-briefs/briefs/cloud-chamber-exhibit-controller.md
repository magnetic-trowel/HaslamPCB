# Controller for a Peltier cloud chamber school exhibit

Hi,

Thanks for taking this on. We have built a tabletop cloud chamber that shows particle tracks in alcohol vapour above a very cold black plate. It works, but it is a tangle: a bench supply, two hobby converters, a gutted mosquito swatter for the high voltage, and someone hovering in case the pump stops. We want one board that runs the chamber, so a teacher presses a button, sees tracks in about fifteen minutes and can teach the lesson without watching it. We will make about ten for schools.

## What the board drives

| Item | Details |
|---|---|
| Two thermoelectric modules | TEC2-19006 two-stage type, each 5 to 6 A when run near 12 V, on 30 cm leads |
| Water pump | 12 V, 6 W, brushless, no tacho wire |
| Radiator fans | three 12 V PC fans, up to 0.25 A each, with tacho |
| Light bar | 12 V LED strip, 5 W, skimming across the plate |
| Field grid | thin wire ring in the lid, on about half a metre of insulated lead |

It also reads the plate temperature, the hot-side water block temperature, a pulse-output flow sensor (5 V, open collector) in the water loop, and a lid switch. For people there is a start/stop button, a knob for the plate set point, and a small display showing plate temperature and what went wrong if it stopped. A USB port for updating firmware and reading a log would be useful. No network, please.

Supply is a bought-in 12 V, 200 W brick on a screw terminal. Everything together comes to roughly 14 A.

## The cooling

The plate has to get below -26 °C before anything appears, and we would like it held at a set point around -30 °C, within a degree. We are close to the limit of what these modules can do. That means two things. First, ripple current heats the modules without pumping any more heat, so switching them on and off with raw PWM is not acceptable; they need smooth, adjustable DC. Second, they want nearly the whole 12 V at full drive, so every tenth of a volt lost on your board is cooling we do not get. Each module should have its own drive and its own current reading, because they crack, and we want to know which one has gone. Bring the power up over a minute or so; sudden steps are hard on the ceramic.

If the water stops, the hot side runs away in about a minute. Loss of flow or a hot block above 55 °C must switch the modules off, and the temperature trip must still work if the processor has hung or a sensor wire has come off.

## The field

A gentle electric field sweeps old ions out and makes the tracks much crisper. We need 500 to 1500 V DC between grid and plate, adjustable, with the plate at supply ground. The real load is practically nothing. A dead short should draw no more than 100 µA, and it should stay there without damage.

Please treat this output seriously. The space it feeds is full of isopropyl alcohol vapour, and children's fingers will be near it. If the grid ever arcs, the energy released in that spark, counting the lead and the grid (about 80 pF together), must be below 0.2 mJ. Opening the lid has to remove the high voltage in hardware and bring the grid below 50 V within a second. The swatter takes half a minute.

## Where it lives

The board sits in a ventilated tray under the chamber, about 160 x 110 mm with 35 mm of height, separated from the vapour by a panel. Alcohol does seep, though, and the cold plate above drips condensation, so assume the board will be damp and slightly fumed at times. No relays, no brushed anything, no exposed high voltage. Dust and moisture across the high-voltage section will turn into tracking sooner or later if the spacing is only just enough. We can coat the board after assembly.

Power input and module terminals should be along one long side, with the high-voltage lead leaving at the far end from the USB port and the knob, which people touch. The tray gets fan air, but not much; 30 °C classrooms are normal.

One nuisance we already met: plate temperature readings moved whenever the cooler current changed. The light should also not flicker on phone cameras, since everyone films it.

## Yours to decide

Processor, converter arrangement, temperature sensor type, how the high voltage is generated and how the fault logic is built are all up to you. We do not need module heating or reversal, battery operation, or alcohol pumping. Tell us if you think the 200 W brick is too small.

Best regards
