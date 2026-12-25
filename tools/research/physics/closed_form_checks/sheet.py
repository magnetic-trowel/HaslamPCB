# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Own sheet PEEC: zero-thickness perfect conductor plane as square bars (exact 4-fold integral of 1/r over rectangles), loop currents, FFT + CG."""
import numpy as np, math
def F(x,y,z):
    """4-fold antiderivative of 1/r in x,x,y,y"""
    r=np.sqrt(x*x+y*y+z*z); e=1e-30
    lx=np.log(np.maximum(x+r,e)); ly=np.log(np.maximum(y+r,e))
    # stable logs for negative arguments
    lx=np.where(x<0,np.log(np.maximum(y*y+z*z,e))-np.log(np.maximum(r-x,e)),lx); ly=np.where(y<0,np.log(np.maximum(x*x+z*z,e))-np.log(np.maximum(r-y,e)),ly)
    o=.5*x*(y*y-z*z)*lx+.5*y*(x*x-z*z)*ly-(x*x+y*y-2*z*z)*r/6
    if np.any(z): o=o-x*y*z*np.arctan2(x*y,z*r)
    return o
def rect(dx,dy,z,a1,b1,a2,b2):
    """int over rect1 (a1 x b1, centre 0) x rect2 (a2 x b2, centre dx,dy) of 1/r"""
    o=0
    for sx,ux in ((1,(a1+a2)/2),(-1,(a1-a2)/2),(-1,(a2-a1)/2),(1,-(a1+a2)/2)):
        for sy,uy in ((1,(b1+b2)/2),(-1,(b1-b2)/2),(-1,(b2-b1)/2),(1,-(b1+b2)/2)):
            o=o+sx*sy*F(dx+ux,dy+uy,z)
    return o
if __name__=='__main__':
    # test vs quadrature
    x,w=np.polynomial.legendre.leggauss(10); 
    def q(dx,dy,z,a1,b1,a2,b2):
        X=np.add.outer(-a1/2*x,dx+a2/2*x).ravel(); Y=np.add.outer(-b1/2*x,dy+b2/2*x).ravel(); w2=np.outer(w,w).ravel()/4
        return a1*b1*a2*b2*np.einsum('i,j,ij',w2,w2,1/np.sqrt(X[:,None]**2+Y[None]**2+z*z))
    for a in ((3,1,.5,1,1,1,1),(2,0,0,1,.5,1.5,1),(0,0,1.5,1,2,1,1)): print(rect(*a),q(*a))
    print("self unit square",rect(0,0,0,1,1,1,1),"exact 4*(ln(1+sqrt2)+(1-sqrt2)/3)=",4*(math.log(1+2**.5)+(1-2**.5)/3)*1)
