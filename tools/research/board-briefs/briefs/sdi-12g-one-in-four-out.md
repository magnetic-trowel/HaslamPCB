# 12G-SDI splitter, one in and four out, for small broadcast trucks

One main 4Kp60 camera feed has to reach two monitors, a recorder and the switcher in each of our four trucks. When the splitter box fails, that truck is off air, and the last model we bought dropped lock on long cables and ran too hot to touch. I want one we can build and keep spares of.

One 75 ohm BNC in, four 75 ohm BNC out, all in a row on one long edge, 130 mm at most, so it fits our panel. It must pass 270 Mb/s, 1.485, 2.97, 5.94 and 11.88 Gb/s SDI, including the 1/1.001 rates, and pick the rate by itself. At 11.88 Gb/s it has to work from 60 m of Belden 1694A on the input, and from 150 m at 2.97. The signal must be reclocked. Outputs need to meet the SMPTE limits for their rate; at 12G that includes edges under 45 ps, and return loss measured at the connector.

The four outputs are independent to the operator. Unplugging one, leaving it open or shorting it must not put a single error on the others.

After 60 m of coax the input is nearly buried, and it sits in the same row as four full-strength copies of itself. Any leakage back into it eats cable reach. At these speeds the BNC footprint is part of the circuit too, so choose a connector really specified for 12G.

Power is the truck's camera supply, 9 to 18 V on a 4-pin XLR wired by pigtail to a locking connector. It gets plugged live and occasionally backwards. Keep consumption below 3 W; there is no fan, the box is closed aluminium, and the truck reaches 45 °C. Switching noise must not turn into output jitter.

Lights on the opposite edge: power, input present, locked, and one per rate. No computer should be needed for normal use. If the chips need setting up, the board does it alone at power-on and is passing video within two seconds.

Several of these chips and BNCs are thinly stocked, so we will buy and supply them ourselves. Ordinary FR4 is preferred if the margin is honest; tell me if it needs better laminate.
