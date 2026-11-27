"""Small GitHub REST client: auth, disk cache, rate-limit handling."""
from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path

import requests

API = "https://api.github.com"
CACHE_DIR = Path(os.environ.get("AGENT_INTENT_CACHE", ".cache"))


class GitHub:
    def __init__(self, token: str | None = None, cache: bool = True, cache_ttl_h: float = 12):
        self.s = requests.Session()
        token = token or os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
        self.s.headers.update({
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "alpic-agent-intent",
        })
        if token:
            self.s.headers["Authorization"] = f"Bearer {token}"
        self.cache = cache
        self.ttl = cache_ttl_h * 3600
        self._last_search = 0.0
        CACHE_DIR.mkdir(parents=True, exist_ok=True)

    # ---------- low level ----------
    def _cache_path(self, url: str, params: dict | None) -> Path:
        key = url + json.dumps(params or {}, sort_keys=True)
        return CACHE_DIR / (hashlib.sha1(key.encode()).hexdigest() + ".json")

    def get(self, path: str, params: dict | None = None, search: bool = False):
        url = path if path.startswith("http") else API + path
        cp = self._cache_path(url, params)
        if self.cache and cp.exists() and time.time() - cp.stat().st_mtime < self.ttl:
            return json.loads(cp.read_text())

        if search:  # search API: 30 req/min authenticated
            wait = 2.1 - (time.time() - self._last_search)
            if wait > 0:
                time.sleep(wait)
            self._last_search = time.time()

        for attempt in range(5):
            try:
                r = self.s.get(url, params=params, timeout=30)
            except requests.exceptions.RequestException:
                time.sleep(2 ** attempt)  # transient network / proxy reset
                continue
            if r.status_code in (403, 429) and (
                r.headers.get("X-RateLimit-Remaining") == "0" or "rate limit" in r.text.lower()
            ):
                reset = int(r.headers.get("X-RateLimit-Reset", time.time() + 30))
                time.sleep(max(2, min(65, reset - time.time() + 1)))
                continue
            if r.status_code >= 500:
                time.sleep(2 ** attempt)
                continue
            if r.status_code in (403, 404, 410, 451):  # blocked, deleted or DMCA'd repo
                return None
            if r.status_code == 422:  # invalid search query: log and skip
                print(f"  ! query rejected: {params}")
                return {"items": []}
            r.raise_for_status()
            data = r.json()
            if self.cache:
                cp.write_text(json.dumps(data))
            return data
        raise RuntimeError(f"GitHub request failed after retries: {url}")

    # ---------- helpers ----------
    def search_issues(self, q: str, max_items: int = 200):
        items, page = [], 1
        while len(items) < max_items:
            data = self.get("/search/issues", {"q": q, "sort": "created", "order": "desc",
                                                "per_page": 100, "page": page}, search=True)
            batch = (data or {}).get("items", [])
            items.extend(batch)
            if len(batch) < 100:
                break
            page += 1
        return items[:max_items]

    def search_issues_window(self, q: str, start, end, slice_cap: int = 900, log=None):
        """All results for q between start and end (dates), bisecting the window
        whenever a slice is larger than the search API can return (1000)."""
        rng = f"{start.isoformat()}..{end.isoformat()}"
        first = self.get("/search/issues", {"q": f"{q} created:{rng}", "sort": "created",
                                             "order": "desc", "per_page": 100, "page": 1}, search=True) or {}
        total = first.get("total_count", 0)
        if total > slice_cap and (end - start).days >= 1:
            mid = start + (end - start) / 2
            from datetime import timedelta
            return (self.search_issues_window(q, start, mid, slice_cap, log)
                    + self.search_issues_window(q, mid + timedelta(days=1), end, slice_cap, log))
        items = list(first.get("items", []))
        page = 2
        while len(items) < min(total, 1000):
            data = self.get("/search/issues", {"q": f"{q} created:{rng}", "sort": "created",
                                                "order": "desc", "per_page": 100, "page": page}, search=True) or {}
            batch = data.get("items", [])
            if not batch:
                break
            items.extend(batch)
            page += 1
        if log and total > len(items):
            log(f"    ! slice {rng} truncated {len(items)}/{total}")
        return items

    def search_repos(self, q: str, max_items: int = 30, sort: str | None = None):
        items, page = [], 1
        while len(items) < max_items:
            params = {"q": q, "per_page": min(100, max_items), "page": page}
            if sort:
                params["sort"] = sort
            data = self.get("/search/repositories", params, search=True) or {}
            batch = data.get("items", [])
            items.extend(batch)
            if len(batch) < params["per_page"]:
                break
            page += 1
        return items[:max_items]

    def repo(self, full_name: str):
        return self.get(f"/repos/{full_name}")

    def repos_batch(self, names: list[str], chunk: int = 20) -> dict[str, dict]:
        """Repo metadata for many repos via the search API (20 per call).
        Works even where /repos/* is restricted, and is ~20x cheaper."""
        out: dict[str, dict] = {}
        names = sorted(set(names))
        for i in range(0, len(names), chunk):
            part = names[i:i + chunk]
            q = " ".join(f"repo:{n}" for n in part)
            data = self.get("/search/repositories", {"q": q, "per_page": 100}, search=True) or {}
            for it in data.get("items", []):
                out[it["full_name"].lower()] = it
        return out

    def org(self, login: str):
        return self.get(f"/orgs/{login}")

    def user(self, login: str):
        return self.get(f"/users/{login}")

    def issue_comments(self, full_name: str, number: int):
        return self.get(f"/repos/{full_name}/issues/{number}/comments", {"per_page": 100}) or []

    def recent_commits(self, full_name: str, since_iso: str):
        return self.get(f"/repos/{full_name}/commits", {"since": since_iso, "per_page": 100}) or []
