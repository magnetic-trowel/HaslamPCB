# Camp battery saver that lets the fridge start

Low-voltage cutouts for camping batteries have two bad habits. They drop out when the fridge compressor starts and drags the battery down for a second, and after a real cutout they see the unloaded battery recover, switch back on, and cycle until morning. I want neither.

It goes between a 12 V lead-acid battery (flooded or AGM) and the camp loads: compressor fridge, water pump, lights, 15 A in total. A switch selects cutoff at 11.8, 11.4 or 10.8 V, within 0.1 V at the box's own terminals. A start dip to 9 V for a few seconds must pass unnoticed. A battery that stays below the setting for a minute must be disconnected. Reconnect only when it has sat above 12.8 V for several minutes, meaning something is charging it.

A push button should give the loads ten more minutes after a cutout.

The board's own draw must stay under 1 mA, connected or cut off, because these batteries get forgotten in sheds for months. That includes any indicator.

The battery is also charged from the car's alternator, so expect 14.8 V and ugly spikes, plus the occasional reversed lead. There is a 20 A blade fuse at the battery. A shorted load should blow that, not the board.

The box is sealed, palm-sized, and may sit in a 50 °C car. It takes 6 mm² cable. I'd prefer no firmware.
