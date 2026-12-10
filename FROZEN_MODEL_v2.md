# ProvChain frozen model v2 (combined)

Frozen at **2026-12-10T13:05:28Z**. Releases published after this time are the prospective test set for v2.

## Definition

- Supervised score: mean probability of the five frozen v1 models (`work/frozen/*.pt`, see FROZEN_MODEL.md).
- Zero-label score: mean reconstruction error of the five `zero_label-mask` models (`work/frozen_v2/*.pt`), scored with `s8_gnn_v2.py` `score(ids, "recon")` (all behaviour features masked).
- Combined score: `(1-w)*F_sup(s_sup) + w*F_zero(s_zero)`, w = 0.2, where F are empirical CDFs over validation ecosystem negatives (`cdf_reference.npz`, `searchsorted(..., side='right')/n`).
- Alert threshold: combined score >= **0.945317** (1% FPR on validation ecosystem negatives).
- w was chosen on validation PR-AUC among the candidates pre-specified in PROTOCOL_v2.md (Experiment C).

## Reference results (development data; test period was inspected during development)

```
{
 "w": 0.2,
 "threshold_combined": 0.9453173239017618,
 "val_PR_AUC_eco": 0.12304529152116374,
 "test_PR_AUC_eco": 0.3765184814895601,
 "test_recall_at_threshold": 0.45323981295925186,
 "test_eco_FPR_at_threshold": 0.0123057085593351,
 "test_incident_recall": 0.49056603773584906
}
```

## Prospective rules

Same as FROZEN_MODEL.md: evaluate only on releases published after the freeze time above, once at least two attack waves or 30 incidents have occurred and 30 days have passed for OSV reports; same labelling rules; full npm base rate as primary view. No change to weights, preprocessing, w, CDF references or threshold.

## SHA-256

```
7b3d772df8d802c0e787e75c00f48262457c005d39f2972235411f0fd6e08c48  work/frozen_v2/zero_label-mask_aug1_lf1_s0.pt
3d91b5640ea3509abb4949c04a89326ff5d69b3330aacaa5fa5038bd26cbda2e  work/frozen_v2/zero_label-mask_aug1_lf1_s1.pt
0bfda547dcf647078b46d8e3e750b8da539c7a838ab645b6d79a284f5a3e439a  work/frozen_v2/zero_label-mask_aug1_lf1_s2.pt
9fb00a7f893a98860eba4adb9114a5d66ece61709c9aef95f87fe9554fe90094  work/frozen_v2/zero_label-mask_aug1_lf1_s3.pt
2ea5893d295ad006d0efb4c02b79e1315b1255c69951f98087b4df0fa4221af9  work/frozen_v2/zero_label-mask_aug1_lf1_s4.pt
e5763567997c29a2412483fbcbdca63b8d2ccd998794534ba85e942730d49501  work/frozen_v2/cdf_reference.npz
d4487753bd20a516b93f5179e82a154c923153ba26c520fe8a90b3f514d8896e  work/frozen_v2/combined_reference_results.json
9c4102cd3f456a66c3722aad1d3c5ef5623569093fc28badd245efdab6332efb  work/frozen/scratch_aug1_lf1_s0.pt
49c41ebfb1352de36766dd05439d03259efd87c0339ab82e0d540827cc737194  work/frozen/scratch_aug1_lf1_s1.pt
74f5aca4cdac981474a3381ae8cdf2258520791f5f408671a94c798feaf58e3c  work/frozen/scratch_aug1_lf1_s2.pt
b02ad44a44ddeafeef95928d71681374c91ad02049ea01b0f8223bd4ed911363  work/frozen/scratch_aug1_lf1_s3.pt
4eb4fbbafedf36ef63fdb02dee1e07e64abcdbebda61a362d5067b4562b26193  work/frozen/scratch_aug1_lf1_s4.pt
895953db164605e5dccdd5d4f35917d3698436193117892c3f797377199d444f  work/gnn/preprocessing.json
5c1916f5ecf57dcfff059429d3707bb3ffbab784b8471b208d92f3bc32f1edcc  pipeline/provchain_model.py
e1efedc6d1bccd17c106e12856664c3fc637f37cdabff710afbb0a0e202aef50  pipeline/s8_gnn_v2.py
59bc83fd16c9f4b70723193a38335fc80512f1a1ce32a8370ffe62574ef33a8f  pipeline/s6_graph_tensors.py
c33da756f3fbce0d8a8092d3ebb9a596bc3352bfd4f4f5b4ae8b5539afe08039  pipeline/s12_combination.py
7a0c64602c5558513418a08b4dd7a87a6e60283b81d36c4d627f4dd33b4f5633  pipeline/s15_freeze_v2.py
```
