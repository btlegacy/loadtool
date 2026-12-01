"""Where the configurator's data lives.

Two back ends:

* LocalStore  - a JSON file next to the app. Fine on your own computer. On
  Streamlit Community Cloud the disk is wiped whenever the app restarts or
  redeploys, so saves there are temporary.
* GitHubStore - a JSON file committed to a GitHub repository through the
  GitHub API. Every Save is a commit, so you also get full history. Use a
  branch other than the one Streamlit deploys from (default "hhc-data"),
  otherwise each save would make Streamlit redeploy the app.

Both use optimistic locking: a save carries the version the user loaded and
is refused with ConflictError if someone else saved in between.
"""
from __future__ import annotations

import base64
import json
import os
from pathlib import Path
from urllib.parse import quote

import requests

ROOT = Path(__file__).resolve().parent.parent
SEED = ROOT / "data" / "seed_state.json"


class ConflictError(Exception):
    """Someone else saved after this user loaded the data."""


def seed_state() -> dict:
    return json.loads(SEED.read_text(encoding="utf-8"))


def _dump(state: dict) -> bytes:
    return json.dumps(state, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


class LocalStore:
    ephemeral = True

    def __init__(self, path: str | os.PathLike):
        self.path = Path(path)
        self.label = f"local file {self.path.name}"

    def _version(self):
        return str(self.path.stat().st_mtime_ns) if self.path.exists() else None

    def load(self):
        if self.path.exists():
            return json.loads(self.path.read_text(encoding="utf-8")), self._version()
        return seed_state(), None

    def save(self, state: dict, base_version):
        if self._version() != base_version:
            raise ConflictError("The data file changed since you loaded it.")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_bytes(_dump(state))
        os.replace(tmp, self.path)
        return self._version()


class GitHubStore:
    ephemeral = False

    def __init__(self, token: str, repo: str, branch: str = "hhc-data", path: str = "data/state.json",
                 base_branch: str | None = None, api: str = "https://api.github.com", session=None):
        self.repo, self.branch, self.path, self.base_branch, self.api = repo, branch, path.lstrip("/"), base_branch, api.rstrip("/")
        self.s = session or requests.Session()
        self.s.headers.update({"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                               "X-GitHub-Api-Version": "2022-11-28"})
        self.label = f"GitHub {repo} · branch {branch} · {self.path}"

    @property
    def _contents(self):
        return f"{self.api}/repos/{self.repo}/contents/{quote(self.path)}"

    def _ensure_branch(self):
        r = self.s.get(f"{self.api}/repos/{self.repo}/git/ref/heads/{quote(self.branch)}", timeout=20)
        if r.status_code == 200:
            return
        if r.status_code != 404:
            r.raise_for_status()
        base = self.base_branch
        if not base:
            info = self.s.get(f"{self.api}/repos/{self.repo}", timeout=20)
            info.raise_for_status()
            base = info.json()["default_branch"]
        head = self.s.get(f"{self.api}/repos/{self.repo}/git/ref/heads/{quote(base)}", timeout=20)
        head.raise_for_status()
        r = self.s.post(f"{self.api}/repos/{self.repo}/git/refs", timeout=20,
                        json={"ref": f"refs/heads/{self.branch}", "sha": head.json()["object"]["sha"]})
        if r.status_code not in (201, 422):  # 422: created meanwhile by someone else
            r.raise_for_status()

    def load(self):
        r = self.s.get(self._contents, params={"ref": self.branch}, timeout=30)
        if r.status_code == 404:  # no branch or no file yet: start from the seed
            return seed_state(), None
        r.raise_for_status()
        meta = r.json()
        if meta.get("encoding") == "base64" and meta.get("content"):
            raw = base64.b64decode(meta["content"])
        else:  # files over 1 MB come without content
            rr = self.s.get(self._contents, params={"ref": self.branch}, timeout=60,
                            headers={"Accept": "application/vnd.github.raw+json"})
            rr.raise_for_status()
            raw = rr.content
        return json.loads(raw.decode("utf-8")), meta["sha"]

    def save(self, state: dict, base_version):
        self._ensure_branch()
        body = {"message": "Update heavy haul configurator data", "branch": self.branch,
                "content": base64.b64encode(_dump(state)).decode("ascii")}
        if base_version:
            body["sha"] = base_version
        r = self.s.put(self._contents, json=body, timeout=60)
        if r.status_code == 409 or (r.status_code == 422 and "sha" in r.text):
            raise ConflictError("Someone saved to GitHub since you loaded the data.")
        r.raise_for_status()
        return r.json()["content"]["sha"]


def get_store(cfg: dict | None = None):
    """cfg is the [github] table from Streamlit secrets (or {})."""
    cfg = dict(cfg or {})
    if cfg.get("token") and cfg.get("repo"):
        return GitHubStore(token=cfg["token"], repo=cfg["repo"], branch=cfg.get("branch", "hhc-data"),
                           path=cfg.get("path", "data/state.json"), base_branch=cfg.get("base_branch"))
    return LocalStore(os.environ.get("HHC_DATA_FILE", ROOT / "data" / "state.json"))
