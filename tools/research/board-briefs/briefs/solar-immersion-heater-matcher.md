# Box to run an ordinary immersion heater straight from solar panels

Four spare solar panels and a hot water cylinder: several of my heating customers have both, and want one to heat the other with no inverter, battery or grid connection. I need the board between.

**Panels.** Four in a row, about 470 W each: 171 volts and 11 amps in full sun, up to 225 volts on a frosty morning with nothing drawn. About 15 m of cable from the roof, neither side earthed.

**Heater.** The standard 3 kW, 230 V element, 18 ohms, give or take 2. In full sun it nearly suits the panels. Under cloud the panels sag to a few dozen volts and most of what they could give is lost. The board has to keep the panels at their best point from about 50 W up to 1.9 kW and turn that into whatever the element will take. I'd like 96 % of it to reach the water at full power, settling within seconds when clouds pass.

**Safety is where I'm fussy.** The thermostat in the cylinder is made for AC. Put this DC through it and the contacts draw an arc and weld shut, and then the tank boils. So the thermostat and its overheat trip must only carry a tiny signal to the board. Separately, a second sensor on the tank must cut the panels off at 80 °C with no software involved, even when the main power transistor has failed short. It must truly break 225 V DC at 12 amps, but only once. A broken sensor wire counts as too hot.

The element's metal sheath is earthed and old ones leak. Notice and stop.

It lives in a 40 °C airing cupboard, in an earthed metal case that can be the heatsink. No fan: people sleep next door. Terminals for 6 mm² cable, solar at one end, heater at the other. The tank wires and controls must be safe for me to touch while testing.

The board powers itself from the panels, starting at dawn unaided. Lights for heating, tank hot and fault; today's energy on a small display. No Wi-Fi. A neighbour's radio must still work.

If plain step-down gets close enough at noon, say so and save the money.
