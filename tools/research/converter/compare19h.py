# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Compare the lowest refined moved layout per family with its fixed-placement control."""
import csv,sys
from pathlib import Path
from report19c import plt,draw,INK


def panels(root,out):
    with (out/'refined.csv').open() as stream:
        rows=list(csv.DictReader(stream))
    fig,axes=plt.subplots(3,2,figsize=(16,16))
    fig.subplots_adjust(left=.035,right=.965,top=.9,bottom=.05,hspace=.36,wspace=.11)
    for family,pair in zip(('east','north','fork'),axes):
        best=min((x for x in rows if x['family']==family and x['arm']=='h' and
                  x['folder'].split('/')[-1] in ('h0','h1','move0','move1')),key=lambda x:float(x['total_W']))
        control=next(x for x in rows if x['index']==best['index'] and x['arm']=='g')
        for ax,row in zip(pair,[control,best]):
            draw(ax,root/row['folder'],dict(host=family),ground_alpha=.085,signal_alpha=.82)
            ax.set_title(f"#{row['index']}   /   M19{row['arm']}      {1000*float(row['total_W']):.1f} mW      "
                         f"{float(row['peak_C']):.1f} °C      {1e6*float(row['ground_V']):.1f} µV RMS",
                         color=INK,weight='bold',fontsize=14,pad=12,loc='left')
    fig.text(.035,.957,'HaslamPCB    /    Same host, different placement strategies',color=INK,weight='bold',fontsize=20)
    fig.text(.035,.928,'M19g   •   Fixed placement with routing restarts',color=INK,fontsize=15)
    fig.text(.525,.928,'M19h   •   Lowest-loss moved finalist per family',color=INK,fontsize=15)
    fig.text(.035,.018,'Front copper in orange, back copper in blue, components in gold. Ground pours shown faintly. Each pair shares identical ports and outline.',color=INK,fontsize=12)
    fig.savefig(out/'paired.png',dpi=155)
    plt.close(fig)


if __name__=='__main__':
    panels(*map(Path,sys.argv[1:]))
