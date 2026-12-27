# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Draw independent outlines, connector arrangements and electrical load cases."""
import random
from fixture19d import HOSTS


def sample(h,seed,index=0):
    rng=random.Random(f'{h}/{seed}/{index}')
    w,y,starts=HOSTS[h]
    if index:
        w,y=rng.randint(68,110),rng.randint(47,78)
    points=[]
    for x,v in starts:
        for _ in range(500):
            if index:
                side=rng.randrange(4)
            elif x<5 or x>w-5:
                side=int(x>5)
            else:
                side=2+int(v>y/2)
            p=([3 if side==0 else w-3,rng.uniform(6,y-6)] if side<2 else
               [rng.uniform(6,w-6),5 if side==2 else y-5])
            if all(abs(p[0]-a)>8 or abs(p[1]-b)>10 for a,b in points):
                points.append(p)
                break
        else:
            raise ValueError('connector packing')
    poses={'J'+str(i+1):[round(x,3),round(v-1.27,3),0] for i,(x,v) in enumerate(points)}
    return dict(width=w,height=y,poses=poses,amps=[rng.uniform(.25,2.4),rng.uniform(.2,1.45),
                rng.uniform(.2,1.45)] if index else [1.5,1.,1.])


if __name__=='__main__':
    import sys,json
    print(json.dumps(sample(sys.argv[1],int(sys.argv[2]))['poses']))
