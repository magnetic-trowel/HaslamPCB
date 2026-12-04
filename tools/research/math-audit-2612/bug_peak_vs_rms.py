# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
import math, numpy as np
from haslam.excite import spectrum as SP, harm as HA, ripple as RP, hotloop as HL, observe as OB
from haslam.physics import criteria as CR, priors as PR
from haslam.intent import units as U
rng = np.random.default_rng(1)

# 1. trapezoid c_n vs FFT of a sampled trapezoid (50%-width D/f, linear edges t_r)
def trap_wave(I, D, tr, f, N=1 << 18):
    T = 1 / f; t = (np.arange(N) + 0.5) / N * T
    tau = D * T          # 50 % width
    # rise centred at 0+tr/2 .. start so that 50% points are tau apart; pulse centred at tau/2 (phase e^{-j pi n D})
    t0 = 0.0
    x = np.clip((t - (t0 - tr / 2)) / tr, 0, 1) - np.clip((t - (t0 + tau - tr / 2)) / tr, 0, 1)
    x += np.clip((t - T - (t0 - tr / 2)) / tr, 0, 1)   # wrap of the rising edge that starts before 0
    return I * x
worst = 0
for _ in range(20):
    I, D, f = rng.uniform(.1, 5), rng.uniform(.05, .9), 10 ** rng.uniform(5, 6.5)
    tr = rng.uniform(.001, min(D, 1 - D) * .9) / f
    w = trap_wave(I, D, tr, f)
    c = np.fft.rfft(w) / len(w)
    n = np.arange(1, 60)
    code = SP.trapezoid(I, D, tr, f, n)
    worst = max(worst, np.max(np.abs(np.abs(code) - np.abs(c[1:60]))) / I)
    # phase too
    ph = np.max(np.abs(code - c[1:60])) / I
    worst_ph = ph
print("trapezoid |c_n| vs FFT, worst abs error / I over 20 random cases x 59 harmonics:", worst, " complex (incl. phase):", worst_ph)
# 2 A D sinc sinc one-sided peak
I, D, f, tr = 1.0, 0.3, 1e6, 20e-9
w = trap_wave(I, D, tr, f)
c = np.fft.rfft(w) / len(w)
print("one-sided peak 2|c_3| FFT", 2 * abs(c[3]), "formula 2 A D sinc sinc", 2 * I * D * abs(np.sinc(3 * D) * np.sinc(3 * tr * f)))
# Parseval: sum 2|c_n|^2 = AC mean square
ac = np.mean(w ** 2) - np.mean(w) ** 2
n = np.arange(1, 200000)
print("Parseval: sum 2|c_n|^2", np.sum(2 * np.abs(SP.trapezoid(I, D, tr, f, n)) ** 2), "time-domain AC mean square", ac)
print("share_beyond(n_max=10):", SP.share_beyond(I, D, tr, f, 10), "brute", 1 - np.sum(2 * np.abs(c[1:11]) ** 2) / ac)
# envelope used in harm.cm: 2I/(n pi) min(1, 1/(n pi f tr)) >= 2|c_n| ?
for D_ in (0.1, 0.3, 0.5, 0.77):
    n = np.arange(1, 3000)
    env = 2 * I / (n * np.pi) * np.minimum(1, 1 / (n * np.pi * f * tr))
    act = 2 * np.abs(SP.trapezoid(I, D_, tr, f, n))
    print(f"  envelope >= actual for D={D_}: {bool(np.all(env >= act - 1e-15))}, max actual/envelope {np.max(act/env):.4f}")
# corners 1/(pi tau), 1/(pi tr)
print("corner 1/(pi tr) =", 1 / (math.pi * tr), "; sources.f_e uses 1/(pi t)")

# 2. harm.peak c1
print("harm.peak c1 (2/pi) sin(pi D) vs FFT fundamental of a rectangle D=0.3:", 2 / math.pi * math.sin(math.pi * .3),
      2 * abs((np.fft.rfft(trap_wave(1, .3, 1e-12, 1e6)) / (1 << 18))[1]))
print("harm.peak(Zf=0.01, Le=1e-9, I=2, D=.3, ti=5e-9, I_off=2.5) ->", HA.peak(0.01, 1e-9, 2, .3, 5e-9, 2.5), "expect vf", .01 * 2 * 2 / math.pi * math.sin(.3 * math.pi), "ve", 1e-9 * 2.5 / 5e-9)

# 3. harm.cm: candidate set vs brute force over every harmonic in band
bad = 0; worst = 0
for _ in range(3000):
    Le, I = 10 ** rng.uniform(-11, -8), rng.uniform(.01, 5)
    fsw = 10 ** rng.uniform(4.5, 8); ti = 10 ** rng.uniform(-10, -6.5)
    u, fw = HA.cm(Le, I, fsw, ti)
    n0, n1 = max(1, math.ceil(30e6 / fsw)), int(230e6 // fsw)
    if n1 < n0:
        continue
    n = np.arange(n0, n1 + 1)
    cn = 2 * I / (n * np.pi) * np.minimum(1, 1 / (n * np.pi * fsw * ti))
    v = 2 * np.pi * n * fsw * Le * cn
    r = v / np.array([CR.cable_v_lim(x * fsw) for x in n])
    worst = max(worst, r.max() / u if u else np.inf)
    bad += r.max() > u * (1 + 1e-6)
print("harm.cm candidates vs brute force over all in-band harmonics: cases where brute > code:", bad, "worst ratio", worst)

# 4. ripple triangle coefficients
def tri(dI, D, N=1 << 18):
    t = (np.arange(N) + .5) / N
    return np.where(t < D, dI * (t / D - .5), dI * (.5 - (t - D) / (1 - D)))
for D_ in (.2, .5, .8):
    w = tri(1.0, D_); c = 2 * np.abs(np.fft.rfft(w) / len(w))[1:8]
    n = np.arange(1, 8)
    code = 1.0 * np.abs(np.sin(n * np.pi * D_)) / (np.pi ** 2 * n ** 2 * D_ * (1 - D_))
    print(f"triangle D={D_}: max |c_n code - FFT| {np.max(np.abs(code - c)):.2e}; RMS^2 {np.mean(w**2):.6f} vs dI^2/12 {1/12:.6f}; "
          f"RP.loss(P=1) {RP.loss(1.0, D_, 1e6, lambda f: np.ones_like(f)):.6f} vs (1/2)*dI^2/12 = {1/24:.6f}")
print("  (P_1 is 1/2 sum R|I|^2 per unit amplitude => flat R: loss = sum c_n^2 * R/2 = R dI^2/12: ok)")

# 5. hotloop.ac_loop_loss with flat R = I^2 D(1-D) R (rect) and vs time-domain AC mean square of the trapezoid
for D_, ti in ((.3, 1e-12), (.3, 20e-9), (.5, 50e-9)):
    got = HL.ac_loop_loss(2.0, D_, 1e6, ti, lambda f: 0.01 * np.ones_like(f))
    w = trap_wave(2.0, D_, max(ti, 1e-12), 1e6)
    print(f"ac_loop_loss D={D_} ti={ti}: {got:.6e}  time-domain R*(ms - mean^2) {0.01*(np.mean(w**2)-np.mean(w)**2):.6e}  I^2 D(1-D) R {4*D_*(1-D_)*.01:.6e}")

# 6. radiated_E vs small loop / Ott
m = np.array([0, 0, 1e-4 * 0.02])      # 1 cm2 x 20 mA
f = 1e8
print("radiated_E", SP.radiated_E(m, f, 10.0), " small loop free space x2: 2*1.316e-14 f^2 A I/r =", 2 * 1.316e-14 * f * f * 1e-4 * .02 / 10,
      " Ott 263e-16:", 263e-16 * f * f * 1e-4 * .02 / 10)
mu0, c0 = 4e-7 * math.pi, 299792458.0
print("  exact eta0 pi/ lambda^2 form:", 2 * 376.730313668 * math.pi * 1e-4 * .02 / (c0 / f) ** 2 / 10)
# cable: short dipole
print("OTT_K", CR.OTT_K, " mu0 =", mu0, " Hertzian dipole eta0 k l I/(4 pi r) coefficient =", 376.730313668 * 2 * math.pi / c0 / (4 * math.pi), "(x2 =", 2 * 376.730313668 * 2 * math.pi / c0 / (4 * math.pi), ")")
print("cable_e(100 MHz, 5 uA, 1 m, 3 m) dBuV/m", 20 * math.log10(CR.cable_e(1e8, 5e-6, 1, 3) / 1e-6), " (doc: 46)")
print("knee", CR.E_CAP_K / (CR.OTT_K * 1), "cable_i_lim(1e8) uA", CR.cable_i_lim(1e8) * 1e6, " cable_v_lim(50e6)*f", CR.cable_v_lim(50e6) * 50e6, " v_lim above knee mV", CR.cable_v_lim(2e8) * 1e3)
print("CISPR32_B_10M V/m", CR.CISPR32_B_10M, "= 30 dBuV/m:", U.to_log(CR.CISPR32_B_10M, "dBuV/m"), "; cispr_b(100e6), (231e6) dB:", U.to_log(float(SP.cispr_b(100e6)), "dBuV/m"), U.to_log(float(SP.cispr_b(231e6)), "dBuV/m"), " at 230e6 exactly:", U.to_log(float(SP.cispr_b(230e6)), "dBuV/m"))

# 7. peak vs RMS: a harmonic of peak amplitude a read by an EMI receiver is a/sqrt2
a = 1e-3
print("1 mV-peak sinusoid: to_log ->", U.to_log(a, "dBuV"), "dBuV; a receiver (RMS-calibrated) reads", 20 * math.log10(a / math.sqrt(2) / 1e-6))

# 8. observe.size cm branch (unused) vs harm.cm
class S: meta = dict(I=1.0, f_sw=1e6, f_e=1 / (math.pi * 5e-9), didt=0)
class O_: kind = "cm"; bound = 0
v, lim = OB.size(O_, S, 1e-9)
print("observe.size cm: V", v, " harm.cm V at same point (4 L I f):", 4 * 1e-9 * 1.0 * 1e6, "-> size() is 2x (6 dB) lower; unused by any caller")

# 9. overshoot criterion / priors
print("overshoot_limits(12):", CR.overshoot_limits(12), " (-12):", CR.overshoot_limits(-12), " (12, 30):", CR.overshoot_limits(12, 30))
print("v_abs_prior: ", [(v, CR.v_abs_prior(v)) for v in (3.3, 5, 12, 12.8, 24, 48, 480, 500)])
b = PR.hot_loop_budget('buck', 12.0, 120.0, 1.5)
print("hot_loop_budget 12 V 120 pF 1.5 ns:", b.value, "(doc 0.78)")
# ODE check of the closed form: LC driven by an erf edge, overshoot a = exp(-(sigma w0)^2/2) exp(-pi/(2Q))
from scipy.integrate import solve_ivp
from scipy.special import erf
L, C, Q = b.value * 1e-9, 120e-12, 8.0
w0 = 1 / math.sqrt(L * C); sig = 1.5e-9 / 2.563; R = 1 / (Q * w0 * C)   # series R: Q = 1/(w0 R C)
vin = lambda t: 0.5 * (1 + erf((t - 6 * sig) / (sig * math.sqrt(2))))
sol = solve_ivp(lambda t, y: [(vin(t) - y[1] - R * y[0]) / L, y[0] / C], [0, 6 * sig + 12 * math.pi / w0], [0, 0], max_step=sig / 50, rtol=1e-9, atol=1e-12)
print("  ODE overshoot fraction", sol.y[1].max() - 1, " closed form target a =", (0.85 * 16 - 12) / 12, " (10-90 % of erf edge /sigma:", 2 * 1.2815515655, ")")
print("decap_budget 3.3 V, 32 pins:", PR.decap_budget(3.3, 32).value, "nH; expect", 0.05 * 3.3 / 0.05 / (2 * math.pi * 0.1))
print("esd_budget", PR.esd_budget().value, " crystal S", PR.crystal_budget(32768)[1], PR.crystal_budget(8e6)[1], PR.crystal_budget(32768, c_load_pf=7)[1])
print("phi continuity at u_sat:", PR.phi(10 - 1e-9), PR.phi(10 + 1e-9), " slope:", (PR.phi(10.001) - PR.phi(10)) / .001, (PR.phi(10) - PR.phi(9.999)) / .001)
print("power_path_budget(5,1)", PR.power_path_budget(5, 1).value, "expect", .05 * 5 * 100 / 1)
print("ownership", [round(PR.ownership_calibrated(p), 3) for p in (.24, .5, .96)])
print("converter_loss_split boost has_diode:", PR.converter_loss_split(1.0, 3.7, 5, 1.5, boost=True, has_diode=True))
