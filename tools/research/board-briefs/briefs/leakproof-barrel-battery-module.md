# Clock battery module for old motherboards that cannot leak

The green 3.6 V NiCd barrel on 386 boards and big-box Amigas leaks and eats the tracks around it. I want a module that solders into the same holes, keeps the clock going, and has nothing in it that can do that again.

My idea is two stores. A supercapacitor of about 1 F fills from the motherboard's own trickle charger and covers nights and weekends. A CR2032 in a holder takes over when the capacitor runs down, so it should last for years, and swaps without soldering.

The clock takes around 5 µA. The coin cell starts 0.6 V below what the board expects, and some clock chips give up at 2.5 V, so I can't spare more than 0.1 V between cell and output.

The cell must never be charged. The board puts up to 5 V on these pins whenever it is on, and a warm case sits at 45 °C. Keep reverse current into the cell below 0.1 µA there. If any one part fails, it still mustn't see more than 5 mA. Many low-drop diodes are too leaky for this.

Holes: two positives 10 mm apart, with the negative 19.5 mm away, centred between them. Stay within 25 x 40 mm and 18 mm tall, because expansion cards pass overhead. Two layers, and please mark the polarity where I can read it once it's fitted.
