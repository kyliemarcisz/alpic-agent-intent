"""Who's on the slope: turn a GitHub login into a person we can actually reach.

GitHub profiles are often blank, but commits are signed. The resolver walks a fixed
ladder and records which step found the person, so every contact is traceable:

  1. profile        public GitHub profile name (when the API allows it)
  2. commit_email   commit search on the login: real name + work-domain email
  3. role_fallback  no person found: route to the owner by role (Lift line hiring
                    manager if we have one, else a title search), keep the signal as opener

Only work-domain emails are kept. Personal addresses are used to confirm a name, never stored.
Manual checks that need hosts outside GitHub (npm / PyPI maintainer, launch-post byline,
CODEOWNERS) are listed in `next_checks` for the reviewer.
"""
from __future__ import annotations

import re
from collections import Counter

FREE_MAIL = {"gmail.com", "googlemail.com", "outlook.com", "hotmail.com", "yahoo.com", "icloud.com",
             "proton.me", "protonmail.com", "me.com", "live.com", "qq.com", "163.com"}
ROLE_TITLES = '(MCP OR agent OR "developer experience" OR "AI platform" OR "AI tooling")'


def _tokens(*names: str) -> set[str]:
    out = set()
    for n in names:
        for w in re.split(r"[^a-z0-9]+", (n or "").lower()):
            if len(w) >= 4 and w not in {"labs", "managed", "inc", "the"}:
                out.add(w)
    return out


def is_work_email(email: str, org: str, company: str) -> bool:
    if not email or "noreply" in email or "@" not in email:
        return False
    domain = email.split("@", 1)[1].lower()
    if domain in FREE_MAIL:
        return False
    label = domain.split(".")[0]
    return any(t in label or label in t for t in _tokens(org, company))


def resolve(gh, login: str, org: str, company: str, lift_line: tuple[str, str] | None = None) -> dict:
    """Return {name, found_via, work_email, fallback, next_checks, steps}."""
    steps, name, via, work_email = [], "", "", ""

    # 1. profile
    prof = gh.user(login) if gh else None
    if prof and prof.get("name"):
        name, via = prof["name"].strip(), "profile"
        steps.append("profile: name found")
    else:
        steps.append("profile: no public name" if prof else "profile: unavailable")

    # 2. commit identity (search API; works even when the profile is blank)
    data = gh.get("/search/commits", {"q": f"author:{login}", "per_page": 100}, search=True) if gh else None
    commits = [i["commit"]["author"] for i in (data or {}).get("items", [])]
    work = [c for c in commits if is_work_email(c.get("email", ""), org, company)]
    pool = work or commits
    names = Counter(c["name"].strip() for c in pool
                    if c.get("name") and c["name"].strip().lower() != login.lower() and " " in c["name"].strip())
    if work:
        work_email = Counter(c["email"].lower() for c in work).most_common(1)[0][0]
    if names and (not name or work):
        name = names.most_common(1)[0][0]
        via = "commit_email (work domain)" if work else "commit_email (personal domain, unconfirmed)"
    steps.append(f"commits: {len(commits)} found, {len(work)} on a {company} domain")

    # 3. role fallback
    fallback = ""
    if not name or not work_email:
        if lift_line:
            fallback = f"Hiring manager for '{lift_line[0]}' ({lift_line[1]})"
        else:
            fallback = f'Sales Navigator: company:"{company}" title:{ROLE_TITLES}'
        if not name:
            via = "role_fallback"
    next_checks = [] if work_email else [
        f"npm / PyPI maintainer of the {company} MCP package",
        "byline on the MCP launch post or changelog entry",
        "CODEOWNERS on the MCP repo",
    ]
    return {"name": name, "found_via": via, "work_email": work_email, "fallback": fallback,
            "next_checks": next_checks, "steps": steps}
