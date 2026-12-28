# Load-sharing module for two 24 V DIN-rail supplies

**Need:** a packaging machine draws up to 16 A at 24 V. The cabinet holds two ordinary 10 A supplies. Simply paralleled, the higher-set unit sits in current limit, hot, while the other loafs. We want each to carry half.

**Supplies:** fixed. No share pin, no remote sense, only a front trimmer. The electrician sets both near 24.5 V with a handheld meter. Allow 300 mV between them, including drift.

**Sharing:** from 4 A total to 16 A, each supply within 10% of half the load. It may take a second to settle after a load step. It must not hunt: both supplies already regulate their own outputs, and the load jumps by several amps at random.

**Heat:** 50 °C cabinet, unventilated. Module loss under 4 W at 16 A. No fan.

**Faults:** a dead or shorted supply must not drag down the other or be fed from it. One unit cannot run the whole machine, so a voltage-free contact tells the PLC to shed load. The survivor then feeds up to 10 A continuously, and may push 13 A before it limits.

**Indication:** a short bar of lights per supply showing its current, readable from 2 m. One more light means the trimmers are too far apart to correct.

**Connections:** screw terminals for 4 mm² wire, plus the contact. DIN-rail carrier.

No processor preferred. Sharing method and sensing are yours.
