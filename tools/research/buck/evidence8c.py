# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Additional requests for the discrete candidate. Keep the M5 study unchanged."""
from real8c import BOM,lands,IO,VO
from intake import questions


def request():
    brief = dict(schema='haslam.buck-study/1',brief='Single synchronous buck',
                 required=dict(vin_V=[11,15],vout_nominal_V=VO,power_out_W=5))
    prompts = [q for q in questions(brief) if q['id']!='circuit']
    for key,refs,description in (
        ('fet',['Q1','Q2'],'Supply Qoss versus VDS, Qgd, recovery charge versus load and di/dt, '
         'switching energy, driver impedance and dead times at 4 to 5 V gate drive and temperature.'),
        ('magnetics',['L1'],'Supply measured DCR, AC winding and core watts separately at 400 to 600 kHz, '
         '1.506 A DC, ripple and temperature. Include bias-dependent incremental inductance and SRF.'),
        ('mlcc',['C1','C2','C3','C4','C6','C7'],'Supply de-embedded complex impedance versus frequency, '
         'DC bias and temperature, stimulus, aging, tolerance and allowable ripple current.'),
        ('controller',['U1'],'Supply measured modulator delay, amplifier gain and phase, limits, '
         'startup, protection and transient evidence for this compensation and load.'),
        ('layout',[],'Supply pad-to-pin and net mapping, solder, thermal contacts and fabrication '
         'constraints for the discrete implementation.'),
        ('quotes',[],'Supply dated regional distributor quantities, currency, lead time and '
         'price breaks for the full BOM including compensation, bias and protection parts.')):
        prompts.append(dict(id=key,owner='research',refs=refs,question=description,
                            columns=['part_text','revision_text','conditions_text','source_text','data_text']))
    return dict(schema='haslam.buck-discrete/1',required=brief['required'],nominal_A=IO,
                parts=[dict(mpn=p,quantity=q,unit_USD=cost,observed_stock=stock,
                            copper_mm=lands()[p]) for p,q,cost,stock in BOM],
                partial_USD=round(sum(q*cost for _,q,cost,_ in BOM),2),
                release=False,questions=prompts)


def divider(reference,upper,lower,bias):
    return reference*(1+upper/lower)+upper*bias


def window(tolerance=.001):
    """Static divider only, no load regulation or finite loop gain."""
    if not 0<=tolerance<1:
        raise ValueError('invalid divider tolerance')
    return [divider(.6+sign*.006,13600*(1+sign*tolerance),
                    3000*(1-sign*tolerance),sign*50e-9) for sign in (-1,1)]


if __name__=='__main__':
    import json
    print(json.dumps(request(),indent=2,allow_nan=False))
