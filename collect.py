"""
ProvChain prospective collector for npm.

Each run:
  1. Reads npm's public changes feed from the last saved position.
  2. Fetches the full registry document of every changed package.
  3. Records every NEW release of an ESTABLISHED package (>= 3 earlier versions,
     package >= 90 days old) with the metadata needed for detection, plus a
     snapshot of the release before it for comparison.
  4. Records DELETIONS: versions it recorded earlier that have since vanished
     (npm deleting a version shortly after release is a strong malicious signal).
  5. Writes results as compressed JSONL shards and saves its state.

Storage: a private Hugging Face dataset repo (set HF_REPO and HF_TOKEN), or a
local folder when HF_REPO is not set (for testing).

Only metadata is stored. Package code (tarballs) is not downloaded.
"""
import gzip
import io
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

REGISTRY = "https://registry.npmjs.org/"
# npm has moved its replication endpoint before; try these in order.
CHANGES_BASES = [
    os.environ.get("NPM_CHANGES_BASE", ""),
    "https://replicate.npmjs.com/registry",
    "https://replicate.npmjs.com",
]
UA = {"User-Agent": "provchain-research-collector (academic; contact via repo)",
      "npm-replication-opt-in": "true"}

MIN_PRIOR_VERSIONS = 3
MIN_AGE_DAYS = 90
DELETION_WATCH_DAYS = 7          # how long to keep checking recorded versions
CHANGES_PAGE = 10000
MAX_CHANGES_PER_RUN = int(os.environ.get("MAX_CHANGES_PER_RUN", "200000"))
THREADS = int(os.environ.get("THREADS", "16"))
HOOKS = ("preinstall", "install", "postinstall", "prepare")

HF_REPO = os.environ.get("HF_REPO")        # e.g. "mudita2/provchain-npm-stream"
HF_TOKEN = os.environ.get("HF_TOKEN")
LOCAL_DIR = os.environ.get("LOCAL_DIR", "collector_data")


def now():
    return datetime.now(timezone.utc)


def parse_ts(s):
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except Exception:
        return None


def http_json(url, tries=4, timeout=60):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            time.sleep(10 * (i + 1) if e.code == 429 else 2 * (i + 1))
        except Exception:
            time.sleep(2 * (i + 1))
    raise RuntimeError(f"failed after {tries} tries: {url}")


# --------------------------------------------------------------------------
# Storage (Hugging Face dataset repo, or a local folder)
# --------------------------------------------------------------------------
class Store:
    def __init__(self):
        self.api = None
        if HF_REPO:
            from huggingface_hub import HfApi
            self.api = HfApi(token=HF_TOKEN)
            self.api.create_repo(HF_REPO, repo_type="dataset", private=True, exist_ok=True)
        else:
            os.makedirs(LOCAL_DIR, exist_ok=True)

    def read_state(self):
        if self.api:
            from huggingface_hub import hf_hub_download
            try:
                p = hf_hub_download(HF_REPO, "state/state.json.gz", repo_type="dataset",
                                    token=HF_TOKEN, force_download=True)
                return json.loads(gzip.open(p).read())
            except Exception:
                return None
        p = os.path.join(LOCAL_DIR, "state", "state.json.gz")
        return json.loads(gzip.open(p).read()) if os.path.exists(p) else None

    def write(self, files, message):
        """files: dict path_in_repo -> bytes"""
        if self.api:
            from huggingface_hub import CommitOperationAdd
            ops = [CommitOperationAdd(path_in_repo=k, path_or_fileobj=io.BytesIO(v))
                   for k, v in files.items()]
            self.api.create_commit(HF_REPO, repo_type="dataset", operations=ops,
                                   commit_message=message)
        else:
            for k, v in files.items():
                p = os.path.join(LOCAL_DIR, k)
                os.makedirs(os.path.dirname(p), exist_ok=True)
                open(p, "wb").write(v)


def gz_jsonl(rows):
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb") as g:
        for r in rows:
            g.write((json.dumps(r, separators=(",", ":")) + "\n").encode())
    return buf.getvalue()


# --------------------------------------------------------------------------
# Changes feed
# --------------------------------------------------------------------------
def changes_base():
    for b in CHANGES_BASES:
        if not b:
            continue
        try:
            info = http_json(b.rstrip("/") + "/", tries=2)
            if info and "update_seq" in info:
                return b.rstrip("/"), info["update_seq"]
        except Exception:
            pass
    raise RuntimeError("npm changes feed not reachable at any known address")


def read_changes(base, since):
    """Yield (seq, package_name, deleted) from `since`, up to MAX_CHANGES_PER_RUN."""
    n = 0
    while n < MAX_CHANGES_PER_RUN:
        q = urllib.parse.urlencode({"since": since, "limit": CHANGES_PAGE})
        page = http_json(f"{base}/_changes?{q}")
        results = (page or {}).get("results", [])
        if not results:
            return
        for r in results:
            yield r["seq"], r["id"], bool(r.get("deleted"))
            n += 1
        since = page.get("last_seq", results[-1]["seq"])
        if len(results) < CHANGES_PAGE:
            return


# --------------------------------------------------------------------------
# Extraction
# --------------------------------------------------------------------------
def version_summary(m):
    dist = m.get("dist") or {}
    scripts = m.get("scripts") or {}
    att = dist.get("attestations") or {}
    npm_user = m.get("_npmUser") or {}
    return {
        "publisher": npm_user.get("name"),
        "publisher_is_trusted": npm_user.get("trustedPublisher") is not None,
        "install_hooks": {k: str(scripts[k])[:300] for k in HOOKS if k in scripts},
        "n_scripts": len(scripts),
        "dependencies": m.get("dependencies") or {},
        "n_dev_dependencies": len(m.get("devDependencies") or {}),
        "n_optional_dependencies": len(m.get("optionalDependencies") or {}),
        "has_bin": bool(m.get("bin")),
        "main": m.get("main"),
        "integrity": dist.get("integrity"),
        "shasum": dist.get("shasum"),
        "unpacked_size": dist.get("unpackedSize"),
        "file_count": dist.get("fileCount"),
        "n_signatures": len(dist.get("signatures") or []),
        "attestation_url": att.get("url"),
        "provenance_predicate": (att.get("provenance") or {}).get("predicateType"),
        "git_head": m.get("gitHead"),
        "node_version": m.get("_nodeVersion"),
        "npm_version": m.get("_npmVersion"),
        "deprecated": m.get("deprecated") is not None,
    }


def extract(doc, since_ts, seen_recent):
    """Return (new_release_rows, deletion_rows, all_release_rows) for one package document.

    all_release_rows: one small record for EVERY version published since since_ts,
    whatever the package's age or size, including versions already removed again
    (still listed in the "time" field but no longer in "versions"). These records give
    the complete sibling activity in a scope that the scope features need."""
    name = doc.get("name") or doc.get("_id")
    times = {k: parse_ts(v) for k, v in (doc.get("time") or {}).items()
             if k not in ("created", "modified", "unpublished")}
    times = {k: v for k, v in times.items() if v}
    created = parse_ts((doc.get("time") or {}).get("created", ""))
    versions = doc.get("versions") or {}
    unpublished = (doc.get("time") or {}).get("unpublished")
    maintainers = sorted(m.get("name") for m in doc.get("maintainers", []) if m.get("name"))
    repo = doc.get("repository")
    repo = repo.get("url") if isinstance(repo, dict) else repo
    rows, dels, light = [], [], []

    ordered = sorted(times.items(), key=lambda kv: kv[1])
    for i, (v, t) in enumerate(ordered):
        if t <= since_ts:
            continue
        light.append({"name": name, "version": v, "published": t.isoformat(),
                      "package_created": created.isoformat() if created else None,
                      "n_prior_versions": i, "live_when_observed": v in versions,
                      "observed": now().isoformat()})
        if v not in versions:
            continue
        prior = ordered[:i]
        age_days = (t - created).days if created else None
        if len(prior) < MIN_PRIOR_VERSIONS or age_days is None or age_days < MIN_AGE_DAYS:
            continue
        prev_v = prior[-1][0]
        prev_t = prior[-1][1]
        recent = [p for p, pt in prior if pt > t - timedelta(days=365)]
        rows.append({
            "name": name, "version": v, "published": t.isoformat(),
            "observed": now().isoformat(),
            "package_created": created.isoformat() if created else None,
            "package_age_days": age_days,
            "n_prior_versions": len(prior),
            "n_versions_last_365d": len(recent),
            "hours_since_prev_release": round((t - prev_t).total_seconds() / 3600, 3),
            "prev_version": prev_v,
            "maintainers": maintainers,
            "repository": repo,
            "dist_tags": doc.get("dist-tags") or {},
            "release": version_summary(versions[v]),
            "prev_release": version_summary(versions[prev_v]) if prev_v in versions else None,
        })

    # deletions of versions we recorded in earlier runs
    for v in seen_recent.get(name, {}):
        if v not in versions:
            dels.append({"name": name, "version": v, "detected_missing": now().isoformat(),
                         "first_recorded": seen_recent[name][v],
                         "package_unpublished": bool(unpublished),
                         "still_in_time_field": v in times})
    return rows, dels, light


def fetch_doc(name):
    return name, http_json(REGISTRY + urllib.parse.quote(name, safe="@"))


# --------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------
def main():
    store = Store()
    state = store.read_state()
    base, current_seq = changes_base()
    run_start = now()

    if state is None:
        state = {"seq": current_seq, "last_run": run_start.isoformat(), "recent": {}}
        store.write({"state/state.json.gz": gzip.compress(json.dumps(state).encode())},
                    "initialise collector state")
        print(f"Initialised at seq {current_seq}. Collection starts from the next run.")
        return

    seq_from = state["seq"]
    since_ts = parse_ts(state["last_run"]) - timedelta(hours=2)   # overlap, deduplicated below
    recent = state.get("recent", {})
    names, deleted_pkgs, last_seq = set(), set(), state["seq"]
    for seq, name, deleted in read_changes(base, state["seq"]):
        last_seq = seq
        (deleted_pkgs if deleted else names).add(name)
    names |= {n for n in recent if n in deleted_pkgs}
    print(f"{len(names)} changed packages since seq {state['seq']}")

    new_rows, del_rows, all_rows, errors = [], [], [], 0
    with ThreadPoolExecutor(THREADS) as ex:
        for name, doc in ex.map(lambda n: _safe(fetch_doc, n), names):
            if doc is None:
                if name in recent:      # whole package gone
                    for v, first in recent[name].items():
                        del_rows.append({"name": name, "version": v,
                                         "detected_missing": now().isoformat(),
                                         "first_recorded": first, "package_unpublished": True,
                                         "still_in_time_field": False})
                continue
            if doc == "ERROR":
                errors += 1
                continue
            r, d, lt = extract(doc, since_ts, recent)
            new_rows += r
            del_rows += d
            all_rows += lt

    # deduplicate against what we already recorded, update the deletion watch list
    fresh = []
    for r in new_rows:
        if r["version"] in recent.get(r["name"], {}):
            continue
        recent.setdefault(r["name"], {})[r["version"]] = r["observed"]
        fresh.append(r)
    for d in del_rows:
        recent.get(d["name"], {}).pop(d["version"], None)
    cutoff = (run_start - timedelta(days=DELETION_WATCH_DAYS)).isoformat()
    recent = {n: {v: t for v, t in vs.items() if t >= cutoff} for n, vs in recent.items()}
    recent = {n: vs for n, vs in recent.items() if vs}

    stamp = run_start.strftime("%Y-%m-%dT%H%M%SZ")
    day = run_start.strftime("%Y/%m/%d")
    files = {}
    if fresh:
        files[f"releases/{day}/{stamp}.jsonl.gz"] = gz_jsonl(fresh)
    if del_rows:
        files[f"deletions/{day}/{stamp}.jsonl.gz"] = gz_jsonl(del_rows)
    if all_rows:   # may repeat across overlapping runs; deduplicate on (name, version) when analysing
        files[f"all_releases/{day}/{stamp}.jsonl.gz"] = gz_jsonl(all_rows)
    state = {"seq": last_seq, "last_run": run_start.isoformat(), "recent": recent}
    files["state/state.json.gz"] = gzip.compress(json.dumps(state).encode())
    files[f"runs/{day}/{stamp}.json"] = json.dumps({
        "run_start": run_start.isoformat(), "seq_from": seq_from, "seq_to": last_seq,
        "changed_packages": len(names), "new_releases": len(fresh),
        "deletions": len(del_rows), "all_releases": len(all_rows), "fetch_errors": errors,
        "collector_version": 2}).encode()
    store.write(files, f"collector run {stamp}: {len(fresh)} releases, {len(del_rows)} deletions, {len(all_rows)} all-release records")
    print(f"Recorded {len(fresh)} releases, {len(del_rows)} deletions, {len(all_rows)} all-release records, {errors} fetch errors.")


def _safe(fn, name):
    try:
        return fn(name)
    except Exception:
        return name, "ERROR"


if __name__ == "__main__":
    sys.exit(main())
