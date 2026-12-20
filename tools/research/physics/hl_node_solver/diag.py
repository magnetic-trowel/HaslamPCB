# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
import pickle, sys, time, numpy as np, scipy.sparse as sp, pyamg
sys.path.insert(0, sys.argv[0].rsplit("/", 1)[0])
from haslam.em import solve as ES
import nodesolvers as NS
d = pickle.load(open(sys.argv[1], "rb"))
net = d["net"]; op = ES.Operator(net)
cap = {}
class _F:
    L = U = sp.csr_matrix((1, 1))
    def solve(self, b): return b
def _grab(Sn):
    cap["Sn"] = Sn
    return _F()
ES.splu_node_system = _grab
S = ES.System(op, d["f"]); A = cap["Sn"].tocsr()
print("n", A.shape[0], "nnz/row", A.nnz/A.shape[0])
dg = A.diagonal(); print("diag phase deg min/max", np.degrees(np.angle(dg)).min(), np.degrees(np.angle(dg)).max())
off = A - sp.diags(dg); od = off.data; print("offdiag phase", np.percentile(np.degrees(np.angle(-od)),[0,5,50,95,100]))
rowsum = np.abs(np.asarray(A.sum(axis=1)).ravel())/np.abs(dg); print("rowsum/diag pct", np.percentile(rowsum,[50,90,99,100]))
b = np.random.default_rng(0).standard_normal(A.shape[0]).astype(complex)
for name, kw in [("sa-default", {}), ("sa-theta0", dict(strength=("symmetric",{"theta":0.0}))),
                 ("sa-evol", dict(strength="evolution")),
                 ("sa-jacobi", dict(presmoother=("jacobi",{"omega":2/3,"iterations":2}), postsmoother=("jacobi",{"omega":2/3,"iterations":2}))),
                 ("sa-nosmoothP", dict(smooth=None)),]:
    t=time.time()
    ml = pyamg.smoothed_aggregation_solver(A, B=np.ones((A.shape[0],1),complex), symmetry="symmetric", max_coarse=2000, **kw)
    ts=time.time()-t; M = ml.aspreconditioner(cycle="V")
    t=time.time(); x, its = NS.cocg(A, b, M, 1e-8, 1000)
    print(name, "levels", len(ml.levels), "oc", round(ml.operator_complexity(),2), "its", its, "setup", round(ts,2), "solve", round(time.time()-t,2))
# real surrogate
Ar = sp.csr_matrix((np.abs(A.data)*np.sign(np.real(A.data*np.exp(-1j*np.angle(dg)[0]))), A.indices, A.indptr), shape=A.shape)
