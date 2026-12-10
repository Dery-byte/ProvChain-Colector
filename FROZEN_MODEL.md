# ProvChain-GNN frozen model manifest

Frozen at: **2026-12-10T09:07:55Z** (UTC). Nothing listed below may change after this time.

## Frozen model
- Architecture: pipeline/provchain_model.py (identical to pipeline/s8_gnn_v2.py)
- Configuration (selected on validation under PROTOCOL_v2.md): trained from scratch,
  fine-tuning augmentation on, full labels; ensemble of seeds 0-4.
- Ensemble score: mean predicted probability of the five models.
- Alert threshold: probability >= 0.901843 (1% FPR on validation ecosystem negatives).
- Reference results on the development test period (June-Dec 2026; NOT the final test):
  see work/frozen/ensemble_reference_results.json
  (PR-AUC 0.297, recall 32.8% at 1.1% FPR, incident recall 48.2%).
- Feature definitions: pipeline/s2_features_tier1.py, pipeline/s5_features_tier3.py,
  pipeline/s6_graph_tensors.py; preprocessing statistics: work/gnn/preprocessing.json.
- Training data: releases published before 2026-01-01 (train); validation Jan-May 2026.

## Prospective (final) test - rules fixed now
1. Window: releases recorded by the collector and published AFTER the freeze time above.
   Releases collected before the freeze are excluded.
2. Evaluate once, when (a) at least two attack waves or at least 30 incidents in
   established packages have occurred in the window, and (b) at least 30 days have passed
   since the window's last release, so that OSV reports have caught up.
3. Labels: same rules as development (scripts/build_labels.py): established packages
   (>= 3 earlier versions, >= 90 days old); OSV-listed versions published > 30 days before
   their report dropped; unlabelled releases within 24 h of a labelled compromise of the
   same package excluded.
4. Primary metric: PR-AUC over ALL established-package releases recorded by the collector
   in the window (true npm base rate). Secondary: the same 19,932 sampled packages used in
   development (comparable base rate); recall, FPR and incident recall at the frozen
   threshold; per-wave recall.
5. Features are computed with the frozen definitions. Any adapter from collector format to
   pipeline inputs is validated BEFORE scoring by recomputing features for releases already
   in the development data and requiring them to match the stored values.
6. The deletion signal recorded by the collector (versions removed after release) is NOT
   a model input; it may be used only as a secondary label source, reported separately.

## Checksums (sha256)
    9c4102cd3f456a66c3722aad1d3c5ef5623569093fc28badd245efdab6332efb  work/frozen/scratch_aug1_lf1_s0.pt
    49c41ebfb1352de36766dd05439d03259efd87c0339ab82e0d540827cc737194  work/frozen/scratch_aug1_lf1_s1.pt
    74f5aca4cdac981474a3381ae8cdf2258520791f5f408671a94c798feaf58e3c  work/frozen/scratch_aug1_lf1_s2.pt
    b02ad44a44ddeafeef95928d71681374c91ad02049ea01b0f8223bd4ed911363  work/frozen/scratch_aug1_lf1_s3.pt
    4eb4fbbafedf36ef63fdb02dee1e07e64abcdbebda61a362d5067b4562b26193  work/frozen/scratch_aug1_lf1_s4.pt
    895953db164605e5dccdd5d4f35917d3698436193117892c3f797377199d444f  work/gnn/preprocessing.json
    3fc666b260f7700b198b44da44f0101e0de275503555867ca091f9833616cbf8  work/frozen/ensemble_reference_results.json
    5c1916f5ecf57dcfff059429d3707bb3ffbab784b8471b208d92f3bc32f1edcc  pipeline/provchain_model.py
    e1efedc6d1bccd17c106e12856664c3fc637f37cdabff710afbb0a0e202aef50  pipeline/s8_gnn_v2.py
    06c0e9443ae507420ad4c3eeac5719158e3b50355eb0813368b278784f9c7144  pipeline/s11_freeze_ensemble.py
    f48694ae84cf4deaa9fda59c8bdb42315d33a627a15dc67996a4900824b6f6d5  pipeline/s2_features_tier1.py
    ebc0e28d05a9e2a56cf4c2cfa1612b07079f35ccc6eaaf4d181cf427342912e0  pipeline/s5_features_tier3.py
    59bc83fd16c9f4b70723193a38335fc80512f1a1ce32a8370ffe62574ef33a8f  pipeline/s6_graph_tensors.py
    f4653ce2bf54f1faeb4ac0432b1bd8f87e4dbb3a16a719c5653e614d194304f8  pipeline/s6b_save_preprocessing.py
    8c372c01e78136a29d17726ad299f7a5f6ecca878abd93c58ae2d1969022c0e6  scripts/build_labels.py
    ddd5c9cc92154f63fe7032d6a877be554472266518c0200a90cfda90f150f3ab  data/labels_npm.csv
