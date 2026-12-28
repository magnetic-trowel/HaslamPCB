# Isolated arc-voltage and touch-off sensor for CNC plasma tables

**Purpose.** An add-on for home-built CNC plasma tables. It reports arc voltage so the motion controller can hold torch height, and detects the torch shield touching the sheet before each pierce. It mounts inside the plasma cutter's case, because raw arc voltage must not leave that case.

**Arc measurement.** The torch is negative and the work clamp positive. Cutting is 100 to 200 V, open circuit near 300 V. Read 0 to 300 V, survive 500 V continuously in either polarity. About 1 V corresponds to 0.1 mm of height, so we need 0.5 V resolution and repeatability with a fresh value every millisecond. Absolute accuracy of 1 % is enough.

**Starting noise.** Many cutters start the arc with high-frequency bursts of several kilovolts on the torch lead. The board must survive them all, with good readings again within 10 ms.

**Touch-off.** While probing, and only then, a floating supply of about 24 V, limited to 20 mA, is applied between shield and sheet. Below 100 ohm is contact; a few kilohms through wet scale or a water table is not. Report within 5 ms. Otherwise the circuit is disconnected from both. Spatter eventually bridges the shield to the nozzle, so full arc voltage will reach this input one day, even during probing. Connection must be impossible in hardware while arc voltage is present. One welded contact must not put the arc onto the low-voltage parts, and it must be reported as a fault.

**Controller side.** Up to 10 m of cable beside motor and torch leads. Arc voltage goes out as a differential 5 V frequency, 100 kHz at zero volts and 900 kHz at full scale, with a coarser divide-by-32 setting for slow controller inputs. Touch and fault are isolated switch outputs for 24 V inputs; probe enable is a 24 V input. The same cable brings 24 V DC, 200 mA maximum.

**Safety.** The controller side is touchable and must have reinforced insulation from everything connected to the torch or work clamp. Conductive metal dust gets into these cases.

**Mechanical.** -10 to 60 °C ambient. High-voltage and controller terminals are pluggable, on opposite ends, and impossible to swap. Isolation, conversion and interlock methods are open.
