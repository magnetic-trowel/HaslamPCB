# Planar shim coils and current drivers for a 0.5 T benchtop NMR

We are building a small proton NMR around a permanent magnet: 0.5 T, so the signal is at 21.3 MHz. The magnet blocks get the field roughly flat; this board does the electrical shimming. One end is a thin tongue that lies on a steel pole face and carries printed coils. The other end, outside the magnet, carries the electronics.

**Geometry.** The pole gap is 14 mm. The sample is a 5 mm tube lying parallel to the pole faces, centred in the gap, and we use 10 mm of its length. The tongue can be at most 1.6 mm thick and 40 mm wide, with 70 mm inside the magnet and a further 20 mm before the first component. The tail can be wider, up to 80 x 80 mm.

**Coils.** Eight independent printed patterns. Four matter most, all measured in the main field direction:

| Correction | Range needed |
|---|---|
| Linear along the tube | ±30 ppm at 5 mm from centre |
| Linear across the tube, both directions | ±10 ppm at 2 mm |
| Quadratic along the tube | ±10 ppm at 5 mm |

The remaining four are your choice, to clean up what those leave behind. Coils on one side of a sample cannot make pure shapes, and that is acceptable: our software measures each pattern and solves for the mix, provided no two are nearly the same. An array of plain loops is as welcome as classic gradient shapes. Please supply a calculated field map per ampere for each pattern.

**Drivers.** Eight bipolar channels, ±250 mA each, all usable at once, set in steps of 10 µA or less. The narrowest line we hope to see is about 1 Hz (0.05 ppm), so once warmed up, each current should stay within 5 µA peak to peak over ten minutes, from DC to 1 kHz. Absolute accuracy of 1 % is plenty. Outputs must be at zero on power-up and if the control link drops.

**Heat.** The magnet loses about 0.1 % of its field per kelvin, so ten millikelvin is already 10 ppm. A separate field lock follows slow uniform drift, but it cannot fix a warm patch on one pole. We want less than 0.5 W in the coils with every channel at 100 mA. Driver heat will be several times that and must not creep down the tongue. We'd like to know how warm the coils are, if that needs no sensor in the gap.

**Materials.** Nothing magnetic on the tongue. That includes nickel under a gold finish, plated component terminations and steel hardware. The near end of the tail still sees some tens of millitesla, so be wary of cored inductors and transformers there.

**Power and control.** 12 V DC from a 3 A bench adapter. Control is USB from the lab PC. The USB side must be isolated: on our breadboard version the PC's ground gave us 50 Hz sidebands.

**The receiver.** A few millimetres from the coils sits a pickup coil listening for microvolts at 21.3 MHz. Anything your converters, clocks or USB put on the coil leads around that frequency goes straight into our spectrum.

Driver topology, supply rails, converter resolution, microcontroller, layer count and coil shapes are open. Six layers are fine if the coils need them. The RF probe, the field lock and the shimming software are ours.
