# Alpic agent-intent outbound: the Agent Avalanche Forecast

Finds the B2B SaaS and devtool teams who, **this month**, are visibly struggling to make their product usable by AI agents, and turns them into leads with a named contact, a dated public signal, a reason to talk now and a ready first touch.

Alpic's brand is the mountain, so the workflow is run like an avalanche control team: watch the snowpack build on each company's MCP surface, forecast the danger, and do **control work** (outreach) before the slide happens in public. Every themed label below is paired with plain words.

Run of **2026-11-26** (window Oct 27 to Nov 26): 25,327 agent-related GitHub threads scanned, 2,114 signals kept across 524 qualifying companies, **13 verified leads** in [`output/final_leads.csv`](output/final_leads.csv), each with its outreach in [`output/the_descent.md`](output/the_descent.md).

![Trail map](output/trail_map.png)

## 1. The intent signal: Loaded slope

**A B2B SaaS or devtool company whose own MCP server is drawing public issues, from users or its team, about hosting, OAuth, remote transport, client compatibility or tool behavior, in the last 30 days.**

| Property | Why it predicts an Alpic deal |
|---|---|
| **They already decided** | Shipping an official MCP server settles "should we be agent-ready?". No education cycle. |
| **They are paying the cost now** | Every issue is engineering time on undifferentiated infra (OAuth, transport, multi-client quirks): the line item Alpic replaces. |
| **Dated and attributable** | GitHub gives the timestamp, the link and the employee carrying the thread. Website-visit intent data gives none of that. |
| **Maps 1:1 to Alpic products** | OAuth / remote issues → MCP Cloud. "Use it in ChatGPT / Claude" → Skybridge + Studio. Tool misbehavior → Beacon audit. Docs / llms.txt → Agent Readiness. |
| **Public demand** | Their own users are asking: the strongest argument a champion can bring to a budget owner. |

## 2. Where it is captured: three weather stations

| Station | Plain meaning | Captured from | How | Weight |
|---|---|---|---|---|
| **Loaded slope** (primary) | Issues and PRs on a company-owned MCP repo | GitHub search API: 392 org-owned MCP repos discovered this run, plus requests for MCP / ChatGPT apps on product repos and employees' MCP PRs | Automated, daily | 5 |
| **Fresh tracks** | Changelog or docs entry launching MCP / agent support | Company changelog pages | Fetch + LLM extraction of dated entries (`stations.collect_fresh_tracks`) | 3 |
| **Lift line** | Open role that will *own* a product MCP server or agent experience | Greenhouse, Ashby, Lever public boards | Regex filter that drops internal-AI roles (`stations.collect_lift_line`) | 3 |

**Two or more stations on one company = a stacked slab**: highest-intent accounts, control work starts that day. This run: **Supabase** and **AssemblyAI** (all three), **GitGuardian** (two).

Fresh tracks and Lift line are stored as dated snapshots in `data/stations/` (the sandbox this ran in blocks ATS and changelog hosts from scripts, so this run's snapshot was captured by fetch and kept with every URL). The collectors in `agent_intent/stations.py` run as-is where the network allows.

**Backcountry watch**: a seed list of 18 travel, insurance and devtool APIs (`config.yaml: watchlist`) is scanned regardless of repo stars. That is how AssemblyAI, whose MCP repo has 2 stars but 70+ November issues, became the #1 lead.

## 3. The workflow, ski names and plain words

```
Snow study ─► Map the slope ─► Avalanche forecast ─► Who's on the slope ─► Beacon check ─► Pick the run ─► The descent ─► Snow Report
```

| Stage | Plain meaning | Code |
|---|---|---|
| **Snow study** | Collect signals from the three stations. GitHub search caps at 1,000 results, so the window is bisected automatically until each slice is fully retrieved | `pipeline.collect`, `stations.py` |
| **Map the slope** | Resolve to one company. Keep organizations whose flagship repo has 400+ stars, drop MCP *consumers* (agents, IDEs, chat UIs, gateways), hyperscalers, protocol owners and MCP-hosting competitors | `pipeline.qualify`, `config.yaml` |
| **Avalanche forecast** | Score = weight × recency decay (12-day half-life) × engagement, summed per company with diminishing returns and a breadth bonus. Mapped to a 5-level danger scale | `pipeline.score`, `forecast.py` |
| **Who's on the slope** | The employee carrying the thread (OWNER / MEMBER / COLLABORATOR, or their MCP PR author), resolved to a real name and work email from their signed commits; role fallback if no one is found | `pipeline._team_members`, `contacts.resolve` |
| **Beacon check** | Agent-readiness check of their server before any touch (Alpic's Beacon audit) | Day 0 of the sequence |
| **Pick the run** | First chair = Tier A, Groomed run = Tier B, Base lodge = Tier C | `build_leads.py` |
| **The descent** | Dated sequence per run, with a first touch generated from the lead's own signal | `output/the_descent.md`, [`OUTREACH.md`](OUTREACH.md) |
| **Snow Report** | Daily Slack digest: avalanche warnings, stacked slabs, level changes, fresh powder | `snow_report.py`, GitHub Action |

A human-in-the-loop layer (`enrichment/verified_leads.yaml`) confirms each contact on their public profile and picks the most Alpic-relevant signal. `build_leads.py` refuses to build a lead whose signal URL is not in the pipeline output, so nothing is hand-typed.

**Tier vs score.** Score measures heat, tier adds buyability. A hot signal at a company that will build in-house (Grafana, MongoDB) is a Groomed run; a team visibly hand-rolling OAuth (Giant Swarm) is First chair. Apify is MCP-mature: a partner, so Base lodge.

### Contact resolution: when a GitHub username has no name

GitHub profiles are often blank, but commits are signed. `agent_intent/contacts.py` runs a fixed ladder for every lead and records which step found the person (`contact_found_via` in the CSV):

| Step | Check | Result this run |
|---|---|---|
| 1 Profile | Public GitHub profile name | Used by the manual verification layer |
| 2 Commit identity | Commit search on the login: real name + **work-domain** email (personal domains only confirm the name) | 8 of 13 leads matched to a work email; the other 5 names confirmed by commit name. AssemblyAI's `hsingh-aai` resolved to **Harnoor Singh** |
| 3 Role fallback | No person, or no work email: route to the Lift line hiring manager, or a Sales Navigator title search (MCP, agent, developer experience, AI platform) | Filled in for the 5 leads without a work email |

Manual next checks (npm / PyPI maintainer, launch-post byline, CODEOWNERS) are listed per lead. Emails are masked in committed outputs; the full list is written to the git-ignored `output/private/contacts.csv`.

## 4. Avalanche forecast levels

| Level | Account score | Meaning | Accounts on Nov 26 |
|---|---|---|---|
| Low | < 3 | A quiet request or two | 267 |
| Moderate | 3 to 8 | Steady demand on their MCP surface | 182 |
| Considerable | 8 to 18 | Auth, hosting or client issues piling up | 61 |
| High | 18+ | Users and team visibly fighting the infra | 13 |
| Extreme | incident | A public trust or security slide (20+ reactions, or a security thread with traction) | 1 (Runpod) |

Thresholds are fixed in `config.yaml`, so a level means the same thing every day.

![Snow Report](output/snow_report.png)

## 5. Leads (run of 2026-11-26)

| # | Run (danger) | Stations | Contact | Company | Lead signal |
|---|---|---|---|---|---|
| 1 | First chair (High) | ■■■ | Harnoor Singh, top committer on assemblyai-mcp | AssemblyAI | OAuth sign-in can be knocked out for all users (Nov 21) |
| 2 | First chair (Extreme) | ■□□ | Donovan Clarke, Staff Front End Engineer | Runpod | Hosted MCP OAuth cannot act for team accounts (Nov 25) |
| 3 | First chair (High) | ■□□ | Quentin Bisson, Engineer | Giant Swarm | Re-audit of their own MCP OAuth library for the new spec (Nov 12) |
| 4 | First chair (High) | ■□□ | Nagesh Bansal, Platform Engineer | SigNoz | A tool returns more than an MCP client accepts (Nov 17) |
| 5 | First chair (High) | ■□□ | Scott Lovegrove, Engineer | Doist (Todoist) | Timeouts on large requests (Nov 18) |
| 6 | First chair (Considerable) | ■□□ | Boris Tyshkevich, Engineer | Altinity | Roadmap to run inside ChatGPT and Claude (Nov 26) |
| 7 | First chair (Considerable) | ■□□ | Fred Navruzov, ML / AI engineer | VictoriaMetrics | Stateless Streamable HTTP behind reverse proxies (Nov 11) |
| 8 | Groomed run (High) | ■■■ | Barry Roodt, AI Tooling Engineer | Supabase | Hosted HTTP auth error points users to the wrong fix (Nov 22) |
| 9 | Groomed run (High) | ■□□ | Ben Sully, Senior Software Engineer | Grafana Labs | Per-user identity and OAuth scopes (Nov 16) |
| 10 | Groomed run (High) | ■□□ | Jason Stirnaman, Technical writer / engineer | InfluxData | Token tools advertised on every product type (Nov 25) |
| 11 | Groomed run (Considerable) | ■□□ | Gagik Amaryan, Developer | MongoDB | No Host / Origin validation on HTTP transport (Nov 18) |
| 12 | Base lodge (High) | ■□□ | Jiří Spilka, AI Engineer | Apify | Tool-choice evals for their MCP server (Nov 26); partner, not buyer |
| 13 | Base lodge (Moderate) | ■□■ | Mathieu Bellon, Senior Product Manager | GitGuardian | Users ask for a patched MCP image (Nov 24) + Principal AI Engineer role |

Stations: ■ = fired, in the order Loaded slope · Fresh tracks · Lift line. Full why-now, signal links and dates in [`output/final_leads.md`](output/final_leads.md); CRM-ready columns (supporting signals, handles, play, opener, buyer to multithread) in [`output/final_leads.csv`](output/final_leads.csv).

## 6. Outreach: the descent

Engineer first, via X DM or LinkedIn, opening with their own thread and a free Beacon check; then the budget owner on LinkedIn with the public demand evidence; within 48 hours of the signal. Never pitched inside their GitHub issue.

| Run | Sequence |
|---|---|
| **First chair** | Day 0 Lift ticket (Beacon check + their server live on Alpic Cloud) → D1 X/LinkedIn engineer → D2 email findings + endpoint → D4 LinkedIn buyer → D6 Fresh powder bump → D8 buyer business case → D12 **Last chair** |
| **Groomed run** | Day 0 automated Beacon check → D1 X/LinkedIn → D3 results + customer story → D6 buyer → D10 Last chair |
| **Base lodge** | Weekly nurture; promoted the day a second station fires |

Per-lead cards with the generated opener: [`output/the_descent.md`](output/the_descent.md). Channel logic and message map: [`OUTREACH.md`](OUTREACH.md).

## Run it

```bash
pip install -r requirements.txt
export GITHUB_TOKEN=...            # any token with public read
python run.py --as-of 2026-11-26   # Snow study → forecast (~15 min cold, seconds when cached)
python build_leads.py              # verified leads + the descent
python snow_report.py              # daily digest (set SLACK_WEBHOOK_URL to post)
python trail_map.py                # output/trail_map.html + .png (needs Chrome for the PNG)
```

## Productionizing

- **Schedule**: the Snow Report Action runs weekday mornings. Next: push stacked slabs and level-ups to the CRM as tasks.
- **Enrichment**: Clay waterfall (GitHub login → LinkedIn → validated work email) plus a buyer lookup by title, replacing the manual profile check.
- **Stations live**: run the Lift line and Fresh tracks collectors on a schedule where ATS and changelog hosts are reachable; add the MCP Registry and npm / PyPI `*-mcp` publishes as a fourth station.
- **Learning loop**: log reply, meeting and pilot rate per station, re-weight `config.yaml` monthly.

## Known limits

- GitHub only sees companies that build in public; closed-source SaaS shows up through Fresh tracks and Lift line instead.
- `author_association` misses private org members, so a few contacts fall back to the committer heuristic. Verification catches it (Grafana's auto-pick was swapped for the maintainer).
- GitGuardian's Lift line comes from a job-alert aggregator, not the ATS itself: confirm the role is still open before the first touch.
