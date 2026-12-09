# ProvChain npm collector

Records every new release of an established npm package (at least 3 earlier
versions, package at least 90 days old) every 30 minutes, together with the
release before it, and records versions that npm deletes afterwards.
Metadata only; no package code is downloaded.

Data layout in the Hugging Face dataset:

    releases/YYYY/MM/DD/<run>.jsonl.gz    one row per new release
    deletions/YYYY/MM/DD/<run>.jsonl.gz   versions recorded earlier that have vanished
    runs/YYYY/MM/DD/<run>.json            run summary (counts, errors)
    state/state.json.gz                   feed position and deletion watch list

Setup: see SETUP.md.
