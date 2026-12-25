# Layer assignment and via minimization

Scope: via-minimization complexity, layer-assignment methods, via costs in tools, via outcomes on benchmarks. Not here: escape layer minimization -> [escape](escape-routing.md); BGA layer bounds -> [BGA survey § 3](bga-routing-survey.md#3-layer-lower-bounds-and-layer-assignment).
Keys: via minimization, CVM, topological via minimization, layer assignment, max-cut, circle graph, NVM, negotiation-based layer assignment, K_v, Via Miser, via_costs, via density per dm², via_limit, layer_pref

## Methods and tool settings

| Work | Contribution |
|---|---|
| Hsu, TCAD'83 "Minimum-Via Topological Routing" | Circle graph selects a maximal via-free net set; layer assignment as max-cut, solved greedily; then geometric mapping (IC, 2-layer) [P-abs] |
| Chen, Kajitani, Chan, TCAS'83 | Polynomial via minimization "for certain types of two-layer PCBs"; junction degrees 2–8; minimum guaranteed for ≤3 segments per junction; supports pre-assigned segments [P-abs] |
| Marek-Sadowska, TCAD'84 | "The simplest problem of this type is NP-complete"; heuristic [P-abs] |
| Shi, GLSVLSI'92 | Signed-hypergraph model of general CVM; linear-time two-layer heuristic [P-abs] |
| Chang & Cong, DAC'97 | Multilayer layer assignment for via minimization (IC) [title] |
| **Liu & Li, ASP-DAC'11 (NVM)** | Negotiation-based layer assignment: ordering "only slightly influences the quality"; additional via cost −10.8% / −2.5% vs two prior methods; via overflow −11.5% with two stages (VLSI) [P-abs] |
| Dayan & Dai (SURF) | Steepest descent on K_v·ViaCost + WiringCost; user K_v trades vias vs length (MCM) [P] |
| Ozdal–Wong; Yan–Kong–Wong; Ma–Young–Wong; Bayless | Escape-specific layer minimization → [escape](escape-routing.md) |
| Altium Situs | More/Less Vias slider; "Via Miser" default strategy; Completion pass makes vias cheaper; blind/buried per Layer Stack Manager [P-doc] |
| Freerouting | via_costs 50, plane_via_costs 5 defaults → [freerouting](freerouting.md) |
| gEDA autoroute | ViaCost 3.5 in + 30× via diameter; NewLayerPenalty 10× ViaCost → [algorithm families](algorithm-families.md#gridless-shape-based-and-tile-routers) |
| ML for package substrates | Learned net ordering for layer assignment beats heuristic scores ([arXiv 2412.21035](https://arxiv.org/abs/2412.21035) [P-abs]) |

## Via cost, SI and outcomes

- Cost/SI (Luzin & Polubasov, vendor): via inductance ~1.1 nH (0.4 × 1.5 mm); ~$1 per extra 300 vias/dm² above 250; ~1000 hits per drill; 2.5–3 min extra drilling per 1000 holes per stack [P/V]. Practitioner complaints → [skepticism](autorouter-skepticism.md).
- Largest reported via reductions come from topology-first and SAT approaches: MonoSAT 4 → 3 layers; TopoR vendor 15–45% fewer vias [V]; pin equivalence 67 → 17 vias. Via count alone is not quality: humans use more vias than Freerouting on PCBWorld.
- PCBWorld D3-A vias per board: reference 1.18, Freerouting 0.74 (routability 0.91, so some connections missing), KRT 3.69, PPO 0.92, GRPO 9.39 (D3-B: reference 6.70, Freerouting 3.48 at routability 1.00) → [PCBWorld](pcbworld.md#results-table-21-5); DeepPCB vendor 0.50–0.59× reference [V]; ModuPlace placement cut vias 40.51% vs SA-PCB → [LLM-guided placement](../placement/llm-guided-placement.md); DATE'23 MCTS router had worse via counts than FreeRouting/DeepPCB.

## Vias in haslam

[I]
Status at HEAD (2026-12-25): not built: no per-class via cost or K_v knob, no `via_limit` / `layer_pref` relation, no via-density report. Built: plane-layer trace cost (`planes="cost"`, `plane_cost` 4×, `plane_strict_share`) in the bridge ([plane layers](freerouting-constraint-bridge.md#freerouting-250-behaviour-the-translation-relies-on)); vias per lane in the bus scorecard (`haslam.bus.scorecard`, report-only); which inner layers become reference planes (`haslam.route.ref_planes`, [routing stages](routing-stages.md#2-the-stages)). Handing Freerouting the human's layer per net is undecided and dropped: opens −11.7 % [−25.9, +4.8] on 26 boards ([dead ends](../../research/dead-ends-2611d.md)). In the joint lab an exact layer assignment was no better than a random one (clean 0.606 vs 0.667, [layer collapse](../../research/joint/layer-collapse-analysis.md)); equal outer-layer cost moved gecko5's bottom copper from 443 to 1,202 mm with opens within noise ([closing opens](../../research/routing/haslam-closing-open-connections.md)). Layer choice alone has not reduced opens here.
- Expose via cost, layer directions and a via-vs-length knob (K_v) per net class; the LLM sets via technology and layer budget from stackup/fab constraints.
- Negotiation-based layer assignment in the in-house router; topology-first planning for critical groups → [topological](topological-routing.md).
- Report via density per dm² (Luzin thresholds), vias per net, reference-plane changes without stitching vias, not just total vias.
- Relation API: `via_limit(net, n)`, `layer_pref(net, layer)` → [LLM routing evidence](llm-routing-evidence.md).

## Open questions

- No modern PCB comparison of layer-assignment methods; most results are IC/MCM.

## Sources

- [routing_classics_supplement.md § Q6, Q2](../../../research_notes/LLM%20driven%20PCB%20placement%20and%20routing/routing_classics_supplement.md); [verification_papers.md § 2.1](../../../research_notes/LLM%20driven%20PCB%20placement%20and%20routing/verification_papers.md)
