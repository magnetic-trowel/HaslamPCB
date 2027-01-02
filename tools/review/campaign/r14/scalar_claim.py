# SPDX-License-Identifier: GPL-3.0-or-later
"""Private audit specialization for frozen one-cell Mesh.claim, no module mutation."""
from types import FunctionType, SimpleNamespace
import numpy as np
import gates12 as g
from haslam.em import kicad, mesh as grid

SOURCES = {
    "gates12": "c08d4edce59a94a2b18a90ffb092582ef3dd26a50c6694af9825f6f80d2338f6",
    "mesh": "6fdd269654258b1f56412724e65df9edd39a6300f45aceb815214c2735486a40",
    "kicad": "b4505743b429274b5d1bf1f2957302a90097c12627802b4b906223a8c1d45ba2",
}


def validate():
    observed = dict(gates12=g.l.sha(g.__file__), mesh=g.l.sha(grid.__file__),
                    kicad=g.l.sha(kicad.__file__))
    if (observed != SOURCES or g.f.BoardMesh is not kicad.BoardMesh
            or kicad.BoardMesh.__init__.__globals__["Mesh"] is not grid.Mesh):
        raise RuntimeError("unexpected source for scalar claim audit")
    return dict(observed, scalar_claim=g.l.sha(__file__))


_INTEGER = (int, np.int32, np.int64)


class ScalarMesh(grid.Mesh):
    def claim(self, layer, cells, net_id):
        if (type(cells) is not tuple or len(cells) != 2 or type(layer) not in _INTEGER
                or type(cells[0]) not in _INTEGER or type(cells[1]) not in _INTEGER
                or type(net_id) is not int or not 0 <= net_id <= 2147483647
                or not 0 <= layer < len(self.layers)
                or not 0 <= cells[0] < self.ny or not 0 <= cells[1] < self.nx):
            return super().claim(layer, cells, net_id)
        j, i = cells
        lab = self.lab[layer]
        changed = lab[j, i] != net_id
        if changed:
            ax, ay = self.face["x"][layer], self.face["y"][layer]
            ax[j, i] = np.nan
            if i:
                ax[j, i-1] = np.nan
            ay[j, i] = np.nan
            if j:
                ay[j-1, i] = np.nan
        lab[j, i] = net_id
        if changed and (self.panel or self.thin):
            j, i = np.intp(j), np.intp(i)
            self.panel.pop((layer, j, i), None)
            for key in ((layer, "x", j, i), (layer, "x", j, i-1),
                        (layer, "y", j, i), (layer, "y", j-1, i)):
                self.thin.pop(key, None)
                self.strip.pop(key, None)


def local_copy(func, **overrides):
    return FunctionType(func.__code__, dict(func.__globals__, **overrides),
                        func.__name__, func.__defaults__, func.__closure__)


class ScalarBoardMesh(kicad.BoardMesh):
    __init__ = local_copy(kicad.BoardMesh.__init__, Mesh=ScalarMesh)


validate()
mesh = local_copy(g.mesh, f=SimpleNamespace(BoardMesh=ScalarBoardMesh))
