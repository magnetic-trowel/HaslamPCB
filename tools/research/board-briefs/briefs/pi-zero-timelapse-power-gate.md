# Power gate for unattended Pi Zero time-lapse cameras

Last season three of our eleven glacier cameras came back with half the pictures. Two went flat because a halted Pi still draws current; one hung and stayed on until it died. I need the Pi truly off.

It stacks on a Pi Zero 2 W: 40-pin header, same 65 x 30 mm outline and holes. Supply is two 3.5 Ah 18650 cells in parallel in an external holder, 3.0 to 4.2 V, charged at base. The Pi with camera averages 250 mA at 5 V and peaks around 1 A.

It wakes the Pi on a schedule, normally four one-minute sessions a day, or when a dry motion contact on a 2 m lead closes. Power goes only when the Pi signals its files are safe. Failing that, cut it after five minutes; the next photo must still happen. Don't start a session the cells can't finish.

Between photos the board, clock included, must draw under 10 µA with the Pi's supply disconnected. Watch the header: an unpowered Pi will drink through any signal line left high.

It must run four months at -20 °C, where the cells sag just as the Pi boots, with under five minutes of clock drift. The Pi sets the schedule and reads battery voltage. Someone will fit both cells backwards, or plug in USB with cells fitted. Neither may do damage. Two layers, please.
