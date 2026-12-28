# Satellite modem board for a drifting ocean buoy

Once this drifting buoy goes overboard, nobody sees it again, so its board must look after itself for a year.

An oceanography lab's instrument hands over a short message every two hours, on 3.3 V serial at 9600 baud. It has its own battery. The board wakes an Iridium 9603N modem, sends the message and sleeps. If a wave spoils the attempt it tries again later. Allow a minute of modem time per message on average, sometimes five in one go.

Power is four D-size lithium thionyl chloride cells, 3.6 V and 19 Ah each. You say how they're joined. They hold plenty but they're feeble, worse when cold: don't pull more than 100 mA from any one. The modem wants 5 V and gulps 1.5 A for 8 ms at a time, with no more than half a volt of sag. Switched on from a stiff supply it can also swallow over 4 A and damage itself. Whatever store you put between mustn't quietly drain the cells. Asleep, the board stays under 60 µA.

A dip must never hang the processor or modem.

The modem plugs into the board; its aerial cable goes straight to the lid. The board sits on the cells in a tube, so it's round, 94 mm at most, with 30 mm above. Expect -5 to 45 °C, constant slamming and damp salt air.
