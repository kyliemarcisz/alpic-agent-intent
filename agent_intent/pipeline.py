"""Signal -> account -> person -> lead pipeline.

Stages
  1. collect   run every signal query through GitHub search for the window
  2. qualify   keep org-owned, B2B SaaS / devtool repos (stars, exclusions, topics)
  3. score     per company: weighted, recency-decayed, engagement-weighted signals
  4. contact   pick the employee who is visibly carrying the topic
  5. explain   write the "why now" from the evidence
"""
from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field, asdict
from datetime import datetime, timedelta, timezone

from .github_client import GitHub

TEAM_ASSOC = {"OWNER", "MEMBER", "COLLABORATOR"}
BOT_RE = re.compile(r"(\[bot\]|bot$|-bot|dependabot|renovate|github-actions|coderabbit|copilot|linear|stale)", re.I)


def _dt(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def signal_score(weight: float, created_at: str, reactions: int, comments: int,
                 now: datetime, half_life_days: float) -> float:
    """weight x recency decay x engagement. Shared by the pipeline, the forecast and the Snow Report."""
    age = max(0.0, (now - _dt(created_at)).total_seconds() / 86400)
    decay = 0.5 ** (age / half_life_days)
    engagement = 1 + math.log1p(reactions + comments) / 2
    return weight * decay * engagement


MAX_PER_AUTHOR = 2  # one prolific filer cannot make an account hot on their own


def cap_authors(sigs, k: int = MAX_PER_AUTHOR) -> list:
    """Keep each author's k strongest signals (input sorted by score desc). Unattributed signals all count."""
    seen: dict = {}
    out = []
    for x in sigs:
        a = (getattr(x, "author", "") or "")
        a = a.lower() if isinstance(a, str) else ""
        if a:
            seen[a] = seen.get(a, 0) + 1
            if seen[a] > k:
                continue
        out.append(x)
    return out


def org_score(sigs) -> float:
    """Signals sorted by score desc, capped per author. Diminishing returns (1, 0.7, 0.49...)
    plus breadth across families."""
    sigs = cap_authors(sigs)
    base = sum(x.score * (0.7 ** i) for i, x in enumerate(sigs))
    fams = {x.family for x in sigs}
    return base * (1 + 0.15 * (len(fams) - 1))


@dataclass
class Signal:
    family: str
    weight: float
    alpic_product: str
    repo: str
    org: str
    number: int
    kind: str
    title: str
    url: str
    author: str
    author_association: str
    created_at: str
    reactions: int
    comments: int
    state: str
    assignees: list = field(default_factory=list)
    score: float = 0.0


@dataclass
class Lead:
    company: str
    org: str
    homepage: str
    stars: int
    score: float
    tier: str
    contact_login: str
    contact_name: str
    contact_role_hint: str
    contact_github: str
    contact_twitter: str
    contact_blog: str
    contact_email_public: str
    contact_evidence: str
    top_signal_title: str
    top_signal_url: str
    top_signal_date: str
    top_signal_family: str
    n_signals: int
    families: str
    official_mcp_repo: str
    why_now: str
    alpic_angle: str
    signal_urls: str


class Pipeline:
    def __init__(self, cfg: dict, gh: GitHub | None = None, log=print):
        self.cfg = cfg
        self.gh = gh or GitHub()
        self.log = log
        as_of = cfg.get("as_of")
        self.now = ((datetime.fromisoformat(as_of) + timedelta(hours=23, minutes=59)).replace(tzinfo=timezone.utc)
                    if as_of else datetime.now(timezone.utc))
        self.start = (self.now - timedelta(days=cfg["window_days"])).replace(hour=0, minute=0)
        self.repo_meta: dict[str, dict] = {}
        self.extra_signals: list[Signal] = []

    # ------------------------------------------------------------ 1. collect
    def _to_signal(self, it: dict, fam: str, spec: dict, kind: str) -> Signal:
        repo = it["repository_url"].split("/repos/")[1]
        return Signal(
            family=fam, weight=spec["weight"], alpic_product=spec["alpic_product"],
            repo=repo, org=repo.split("/")[0], number=it["number"], kind=kind,
            title=it["title"].strip(), url=it["html_url"],
            author=it["user"]["login"], author_association=it.get("author_association", ""),
            created_at=it["created_at"],
            reactions=(it.get("reactions") or {}).get("total_count", 0),
            comments=it.get("comments", 0), state=it["state"],
            assignees=[a["login"] for a in it.get("assignees") or []],
        )

    def _discover_official_mcp_repos(self) -> list[dict]:
        spec = self.cfg["official_mcp_repos"]
        start = self.start.date().isoformat()
        excl = {o.lower() for o in self.cfg["filters"]["exclude_orgs"]}
        repos = []
        for q in spec["queries"]:
            hits = self.gh.search_repos(f"{q} pushed:>={start}", max_items=spec["max_repos"], sort="updated")
            repos += [h for h in hits if h["owner"]["type"] == "Organization"
                      and h["owner"]["login"].lower() not in excl
                      and "mcp" not in h["owner"]["login"].lower()]
        uniq = {r["full_name"]: r for r in repos}
        # Backcountry watch: seed accounts are scanned whatever their stars (an official MCP
        # repo of a real company can have 2 stars). Appended last so earlier batches stay cached.
        self.watch_only_repos: set[str] = set()
        watch = list((self.cfg.get("watchlist") or {}).keys())
        for i in range(0, len(watch), 20):
            q = " ".join(f"user:{o}" for o in watch[i:i + 20]) + " mcp in:name fork:false"
            for h in self.gh.search_repos(q, max_items=100):
                if h["full_name"] not in uniq:
                    uniq[h["full_name"]] = h
                    self.watch_only_repos.add(h["full_name"])
        for r in uniq.values():
            self.repo_meta[r["full_name"]] = r
        self.log(f"  [official_mcp_repos] {len(uniq)} org-owned MCP repos "
                 f"({len(self.watch_only_repos)} added by the Backcountry watch)")
        return list(uniq.values())

    def collect(self) -> list[Signal]:
        seen: dict[str, Signal] = {}
        s0, s1 = self.start.date(), self.now.date()

        def add(sig):
            prev = seen.get(sig.url)
            if prev is None or sig.weight > prev.weight:
                seen[sig.url] = sig

        for fam, spec in self.cfg["signals"].items():
            if spec.get("source") == "per_org":
                continue
            if spec.get("source") == "official_mcp_repos":
                self.official_mcp = self._discover_official_mcp_repos()
                names = [r["full_name"] for r in self.official_mcp]
                for i in range(0, len(names), 15):
                    q = " ".join(f"repo:{n}" for n in names[i:i + 15]) + " is:issue"
                    items = self.gh.search_issues_window(q, s0, s1, log=self.log)
                    for it in items:
                        add(self._to_signal(it, fam, spec, "issue"))
                self.log(f"  [{fam}] {sum(1 for x in seen.values() if x.family == fam)} issues in official MCP repos")
                continue
            kind = spec.get("kind", "issue")
            for q in spec["queries"]:
                items = self.gh.search_issues_window(f"{q} is:{kind}", s0, s1, log=self.log)
                n = 0
                for it in items:
                    if spec.get("team_only") and it.get("author_association") not in TEAM_ASSOC:
                        continue
                    add(self._to_signal(it, fam, spec, kind))
                    n += 1
                self.log(f"  [{fam}] {n:>5}  {q} is:{kind}")
        self.log(f"collected {len(seen)} unique signals")
        return list(seen.values())

    # ------------------------------------------------------------ 2. qualify
    def _is_consumer(self, m: dict) -> bool:
        f = self.cfg["filters"]
        topics = set(m.get("topics") or [])
        desc = m.get("description") or ""
        if topics & set(f["consumer_topics"]):
            return True
        if re.search(f["consumer_description_regex"], desc):
            return True
        # soft topics (ai-agents, assistant...) only count if the repo is not a product *for* agents
        if topics & set(f.get("consumer_soft_topics", [])) and not re.search(f["provider_description_regex"], desc):
            return True
        return False

    def _flagships(self, owners: list[str]) -> dict[str, dict]:
        """Most-starred repo per owner (>= min_stars), via batched repo search.
        Owners with no repo above the bar simply do not appear."""
        best: dict[str, dict] = {}
        min_st = self.cfg["filters"]["min_stars"]

        def run(batch):
            q = " ".join(f"user:{o}" for o in batch) + f" fork:false stars:>={min_st}"
            for h in self.gh.search_repos(q, max_items=1000, sort="stars"):
                o = h["owner"]["login"]
                if o not in best or h["stargazers_count"] > best[o]["stargazers_count"]:
                    best[o] = h

        owners = sorted(set(owners))
        for i in range(0, len(owners), 50):
            run(owners[i:i + 50])
        return best

    def qualify(self, signals: list[Signal]) -> list[Signal]:
        f = self.cfg["filters"]
        excl_orgs = {o.lower() for o in f["exclude_orgs"]}
        reviewed = {o.lower() for o in (self.cfg.get("reviewed_exclude") or {})}
        excl_words = [w.lower() for w in f["exclude_name_contains"]]
        cand = [s for s in signals if s.org.lower() not in excl_orgs and "mcp" not in s.org.lower()]
        watch_only = getattr(self, "watch_only_repos", set())
        flag = self._flagships(list({s.org for s in cand if s.repo not in watch_only}))  # stable batches
        watch = {o.lower() for o in (self.cfg.get("watchlist") or {})}
        missing = sorted({s.org for s in cand if s.org.lower() in watch} - set(flag))
        if missing:
            flag.update(self._flagships(missing))
        specs = self.cfg["signals"]

        def title_ok(s):
            sp = specs[s.family]
            if sp.get("title_must_match") and not re.search(sp["title_must_match"], s.title):
                return False
            return not (sp.get("title_must_not_match") and re.search(sp["title_must_not_match"], s.title))

        cand = [s for s in cand if s.org.lower() not in reviewed and title_ok(s)]
        orgs = {s.org for s in cand}
        self.log(f"qualifying {len(orgs)} candidate orgs")
        keep_orgs = set()
        self.reject_reason: dict[str, str] = {}
        for o in orgs:
            m = flag.get(o)
            if o.lower() in watch:  # seed accounts were qualified by hand
                keep_orgs.add(o)
                continue
            if not m:
                self.reject_reason[o] = "not an org / no public repos"; continue
            if m["owner"]["type"] != f["owner_type"]:
                self.reject_reason[o] = "user account"; continue
            if m["stargazers_count"] < f["min_stars"]:
                self.reject_reason[o] = f"flagship {m['stargazers_count']} stars"; continue
            if self._is_consumer(m):
                self.reject_reason[o] = f"MCP consumer: {m['full_name']}"; continue
            keep_orgs.add(o)
        self.flagship = flag
        # signal repos must not themselves be consumer repos or tutorials
        sig_repos = {s.repo for s in cand if s.org in keep_orgs and s.repo not in self.repo_meta}
        self.repo_meta.update({k: v for k, v in self.gh.repos_batch(list(sig_repos)).items()})
        meta_ci = {k.lower(): v for k, v in self.repo_meta.items()}
        out = []
        for s in cand:
            if s.org not in keep_orgs:
                continue
            m = meta_ci.get(s.repo.lower())
            if not m or m.get("archived"):
                continue
            if any(w in m["name"].lower() for w in excl_words):
                continue
            if s.family != "mcp_server_pain" and self._is_consumer(m):
                continue
            self.repo_meta[s.repo] = m
            out.append(s)
        self.log(f"{len(out)} signals across {len({s.org for s in out})} qualifying orgs")
        return out

    # ------------------------------------------------------------ 3. score
    def _signal_score(self, s: Signal) -> float:
        return signal_score(s.weight, s.created_at, s.reactions, s.comments,
                            self.now, self.cfg["scoring"]["recency_half_life_days"])

    def score(self, signals: list[Signal]) -> dict[str, dict]:
        by_org: dict[str, dict] = defaultdict(lambda: {"signals": [], "score": 0.0})
        for s in signals:
            s.score = self._signal_score(s)
            by_org[s.org]["signals"].append(s)
        for org, acc in by_org.items():
            acc["signals"].sort(key=lambda x: -x.score)
            acc["score"] = self._org_score(acc["signals"])
        return by_org

    @staticmethod
    def _org_score(sig: list[Signal]) -> float:
        return org_score(sig)

    # ------------------------------------------------------------ 4. contact
    def _team_members(self, org: str, sigs: list[Signal]) -> Counter:
        """Count visible engagement by people who work at the company."""
        c: Counter = Counter()
        for s in sigs[:8]:
            if s.author_association in TEAM_ASSOC and not BOT_RE.search(s.author):
                c[s.author] += 3 if s.kind == "pr" else 2
            for a in s.assignees:
                if not BOT_RE.search(a):
                    c[a] += 2
            if s.comments:
                for cm in self.gh.issue_comments(s.repo, s.number) or []:
                    login = cm["user"]["login"]
                    if cm.get("author_association") in TEAM_ASSOC and not BOT_RE.search(login):
                        c[login] += 1
        # who inside the company is shipping MCP / agent work right now
        start, end = self.start.date().isoformat(), self.now.date().isoformat()
        spec = self.cfg["signals"].get("mcp_build")
        have = {s.url for s in sigs}
        for pr in self.gh.search_issues(f"org:{org} mcp in:title is:pr created:{start}..{end}", max_items=50):
            login = pr["user"]["login"]
            if pr.get("author_association") in TEAM_ASSOC and not BOT_RE.search(login):
                c[login] += 2
                if spec and pr["html_url"] not in have:
                    sig = self._to_signal(pr, "mcp_build", spec, "pr")
                    sig.score = self._signal_score(sig)
                    sigs.append(sig)
                    self.extra_signals.append(sig)  # kept so outputs include employee PRs
                    have.add(sig.url)
        sigs.sort(key=lambda x: -x.score)
        return c

    def _official_mcp_repo(self, org: str) -> str:
        known = [r for r in getattr(self, "official_mcp", []) if r["owner"]["login"] == org]
        if known:
            return max(known, key=lambda r: r["stargazers_count"])["full_name"]
        hits = self.gh.search_repos(f"org:{org} mcp in:name,description fork:false", max_items=5)
        hits = [h for h in hits if "mcp" in (h["name"] + (h.get("description") or "")).lower()]
        return hits[0]["full_name"] if hits else ""

    def _fallback_committer(self, repo: str) -> str:
        since = (self.now - timedelta(days=90)).isoformat()
        commits = self.gh.recent_commits(repo, since)
        c = Counter(cm["author"]["login"] for cm in commits
                    if cm.get("author") and not BOT_RE.search(cm["author"]["login"]))
        return c.most_common(1)[0][0] if c else ""

    # ------------------------------------------------------------ 5. explain + assemble
    def _why_now(self, org_name: str, sigs: list[Signal], contact: str, mcp_repo: str) -> str:
        top = sigs[0]
        d = _dt(top.created_at).strftime("%b %d")
        ext = [s for s in sigs if s.author_association not in TEAM_ASSOC]
        internal = [s for s in sigs if s.author_association in TEAM_ASSOC]
        parts = [f"{len(sigs)} agent-related {'thread' if len(sigs) == 1 else 'threads'} on {org_name}'s GitHub in "
                 f"{self.cfg['window_days']} days; latest weighted: \"{top.title[:90]}\" ({d})."]
        if ext:
            parts.append(f"{len(ext)} raised by users/customers (outside demand).")
        if internal:
            parts.append(f"{len(internal)} opened by the team itself (they are building now).")
        if mcp_repo:
            parts.append(f"Already ships {mcp_repo}, so the open question is hosting, auth and distribution, not whether.")
        if contact:
            parts.append(f"@{contact} is the employee carrying the thread.")
        return " ".join(parts)

    def leads(self, scored: dict[str, dict]) -> list[Lead]:
        sc = self.cfg["scoring"]
        ranked = sorted(scored.items(), key=lambda kv: -kv[1]["score"])[: sc["top_n"] * 2]
        out: list[Lead] = []
        for org, acc in ranked:
            sigs = acc["signals"]
            om = self.gh.org(org) or {}  # optional: REST may be restricted
            if not om.get("blog"):
                om["blog"] = (self.flagship.get(org) or {}).get("homepage") or next(
                    (self.repo_meta[s.repo].get("homepage") for s in sigs
                     if s.repo in self.repo_meta and self.repo_meta[s.repo].get("homepage")), "")
            team = self._team_members(org, sigs)
            mcp_repo = self._official_mcp_repo(org)
            score = self._org_score(sigs)  # re-scored: team PRs may have been added
            if team:
                score += sc["team_engagement_bonus"]
            if mcp_repo:
                score += sc["official_mcp_repo_bonus"]
            contact = team.most_common(1)[0][0] if team else (
                self._fallback_committer(mcp_repo or sigs[0].repo))
            evidence = ("engaged on signal threads" if team else
                        f"top committer to {mcp_repo or sigs[0].repo} (90d)") if contact else ""
            u = (self.gh.user(contact) if contact else None) or {}
            stars = (self.flagship.get(org) or {}).get("stargazers_count", 0)
            top = sigs[0]
            fams = Counter(s.family for s in sigs)
            out.append(Lead(
                company=om.get("name") or org, org=org, homepage=om.get("blog") or "",
                stars=stars, score=round(score, 2), tier="",
                contact_login=contact, contact_name=u.get("name") or "",
                contact_role_hint=(u.get("bio") or "").replace("\n", " ")[:160],
                contact_github=u.get("html_url") or "",
                contact_twitter=u.get("twitter_username") or "",
                contact_blog=u.get("blog") or "", contact_email_public=u.get("email") or "",
                contact_evidence=evidence,
                top_signal_title=top.title, top_signal_url=top.url,
                top_signal_date=top.created_at[:10], top_signal_family=top.family,
                n_signals=len(sigs), families=", ".join(f"{k}:{v}" for k, v in fams.most_common()),
                official_mcp_repo=mcp_repo,
                why_now=self._why_now(om.get("name") or org, sigs, contact, mcp_repo),
                alpic_angle=top.alpic_product,
                signal_urls=" | ".join(s.url for s in sigs[:5]),
            ))
        out.sort(key=lambda l: -l.score)
        out = out[: sc["top_n"]]
        for i, l in enumerate(out):
            l.tier = "A" if i < max(3, len(out) // 4) else ("B" if i < len(out) // 2 else "C")
        return out

    def run(self):
        self.log(f"window {self.start.date()} -> {self.now.date()}")
        raw = self.collect()
        q = self.qualify(raw)
        from .stations import load_station_signals
        stations = load_station_signals(self.cfg, self.start, self.now)
        self.log(f"stations: {len(stations)} Fresh tracks / Lift line signals from snapshots")
        q = q + stations
        scored = self.score(q)
        leads = self.leads(scored)
        return raw, q + self.extra_signals, leads


def to_rows(objs):
    return [asdict(o) for o in objs]
