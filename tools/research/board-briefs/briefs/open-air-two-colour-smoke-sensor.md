# Smoke sensor that ignores sawdust

Smoke alarms in joinery shops and barns fill with dust, go off at every sanding job, and get pulled down within months. I want one with no chamber to clog. It looks at the open air a few centimetres below its face and uses blue and infrared light at two different scattering angles to tell fine smoke from sawdust and steam. It's an extra early warning. The certified alarms stay up.

It must run ten years on one 1.2 Ah, 9 V lithium battery, checking every ten seconds and faster once something looks odd. That leaves about 8 µA average for everything. Add a piezo sounder (85 dB at 3 m), a test button, and an event log I can read over USB-C on my bench.

Smoke worth reporting gives only a few nanoamps in the photodiode, with a 100 mA flash from the infrared LED. Shop lights and an open door give several microamps, and fluorescent tubes flicker at tens of kilohertz. The LEDs and photodiode share one round board, 90 mm at most, so light creeping through or along the board, or the flash getting into the amplifier electrically, reads exactly like smoke.

Optics face down; everything tall goes on the other side, battery included. A printed holder sets the angles, so use ordinary 5 mm leaded optics. Expect -10 to 45 °C and dusty lenses.
