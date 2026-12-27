# Two fake temperature sensors on an Arduino shield

My students test heating thermostats and car engine controllers, and we can't freeze or boil a real sensor in every lesson. I'd like an Uno R3 shield that stands in for two NTC thermistors, so a sketch can walk a controller through a cold start or an overheat.

Each channel is a two-wire resistance from 100 ohm to 100 kohm, set in steps of 3 % or finer. The sketch should know the true value within 1 % anywhere in that range, including the bottom end, where the switches themselves count.

The controller must not be able to tell it from a real sensor. Many use a 5 V pull-up; some pulse it, reverse it or measure away from ground. So each channel has to float, from the Arduino and from the other channel, and behave the same in either direction with up to 5 V across it. These are low-voltage circuits only.

Changing value must never look like a broken or shorted sensor, even for a millisecond, because controllers log that as a fault. Before the sketch starts, though, both channels should read as unplugged.

Pluggable screw terminals, with leads of about a metre. Everything runs from the Uno on a laptop's USB port, so watch the total current. Leave the I2C pins free and let another shield stack on top. Two layers, easy to repair.
