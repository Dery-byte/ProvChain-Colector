"""
ProvChain maintainer-portfolio crawler (slow, resumable).

For each npm maintainer in maintainers.txt, fetches the list of packages they can
publish (registry endpoint /-/user/<name>/package). The registry rate-limits this
endpoint, so the crawler makes at most ~1 request per second, backs off on HTTP 429,
stops after a time budget, and resumes next run where it stopped.

Output (Hugging Face dataset, or LOCAL_DIR when HF_REPO is unset):
  maintainers/portfolios/<run>.jsonl.gz   {"maintainer", "packages", "http", "fetched"}
  maintainers/state.json.gz               names already done
"""
import gzip, io, json, os, sys, time, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timezone

HF_REPO, HF_TOKEN = os.environ.get("HF_REPO"), os.environ.get("HF_TOKEN")
LOCAL_DIR = os.environ.get("LOCAL_DIR", "crawler_data")
BUDGET_MIN = float(os.environ.get("BUDGET_MINUTES", "50"))
PAUSE = float(os.environ.get("PAUSE_SECONDS", "1.1"))
NAMES_FILE = os.environ.get("MAINTAINERS_FILE", "maintainers.txt")
UA = {"User-Agent": "provchain-research-crawler (academic; slow, resumable)"}


def now():
    return datetime.now(timezone.utc)


class Store:
    def __init__(self):
        self.api = None
        if HF_REPO:
            from huggingface_hub import HfApi
            self.api = HfApi(token=HF_TOKEN)

    def read_state(self):
        if self.api:
            from huggingface_hub import hf_hub_download
            try:
                p = hf_hub_download(HF_REPO, "maintainers/state.json.gz", repo_type="dataset",
                                    token=HF_TOKEN, force_download=True)
                return json.loads(gzip.open(p).read())
            except Exception:
                return {"done": []}
        p = os.path.join(LOCAL_DIR, "maintainers/state.json.gz")
        return json.loads(gzip.open(p).read()) if os.path.exists(p) else {"done": []}

    def write(self, files, msg):
        if self.api:
            from huggingface_hub import CommitOperationAdd
            self.api.create_commit(HF_REPO, repo_type="dataset", commit_message=msg,
                                   operations=[CommitOperationAdd(path_in_repo=k, path_or_fileobj=io.BytesIO(v))
                                               for k, v in files.items()])
        else:
            for k, v in files.items():
                path = os.path.join(LOCAL_DIR, k)
                os.makedirs(os.path.dirname(path), exist_ok=True)
                open(path, "wb").write(v)


def fetch(name):
    url = "https://registry.npmjs.org/-/user/" + urllib.parse.quote(name) + "/package"
    for attempt in range(6):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                return 200, sorted(json.load(r))
        except urllib.error.HTTPError as e:
            if e.code == 429:
                time.sleep(30 * (attempt + 1))          # rate limited: back off
                continue
            return e.code, []
        except Exception:
            time.sleep(5 * (attempt + 1))
    return 0, None                                      # give up for now; retried next run


def main():
    store = Store()
    state = store.read_state()
    done = set(state.get("done", []))
    names = [l.strip() for l in open(NAMES_FILE) if l.strip()]
    todo = [n for n in names if n not in done]
    print(f"{len(names)} maintainers, {len(done)} done, {len(todo)} to go", flush=True)
    if not todo:
        print("Crawl complete.")
        return
    start, rows = time.time(), []
    for n in todo:
        if (time.time() - start) / 60 > BUDGET_MIN:
            break
        code, pk = fetch(n)
        if pk is not None:
            rows.append({"maintainer": n, "packages": pk, "http": code, "fetched": now().isoformat()})
            done.add(n)
        time.sleep(PAUSE)
    stamp = now().strftime("%Y-%m-%dT%H%M%SZ")
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb") as g:
        for r in rows:
            g.write((json.dumps(r) + "\n").encode())
    store.write({f"maintainers/portfolios/{stamp}.jsonl.gz": buf.getvalue(),
                 "maintainers/state.json.gz": gzip.compress(json.dumps({"done": sorted(done)}).encode())},
                f"maintainer crawl {stamp}: +{len(rows)} ({len(done)}/{len(names)})")
    print(f"Fetched {len(rows)} portfolios this run; {len(done)}/{len(names)} done.", flush=True)


if __name__ == "__main__":
    sys.exit(main())
