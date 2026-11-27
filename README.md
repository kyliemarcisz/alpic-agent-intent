# Alpic agent-intent outbound

## TL;DR

| Task 1 asks for | Answer |
|---|---|
| **The intent signal** | A B2B SaaS or devtool company whose **own MCP server is drawing public issues** (OAuth, hosting, remote transport, client compatibility) in the last 30 days. They already decided to be agent-ready, and they are paying engineers to fight the infra Alpic replaces. |
| **Where it is captured** | GitHub issues and pull requests on company-owned MCP repos, via the search API (automated, daily). Two v1 enrichers stack on top: MCP launches in changelogs, and job posts for someone to own the MCP server. |
| **The workflow** | `run.py` collects and scores, `build_leads.py` verifies and writes leads + outreach, `snow_report.py` posts the daily digest. Every lead traces back to a captured signal URL, or the build fails. |
| **The run** | Nov 26, 2026: 25,327 threads scanned, 2,114 signals kept across 524 companies, **13 leads** in [`output/final_leads.csv`](output/final_leads.csv) (name, role, company, signal link + date, why now). |
| **Outreach** | Engineer first on LinkedIn or X with a free Beacon check of their server, buyer second with the public evidence. Dated sequences per tier and a first message per lead in [`output/the_descent.md`](output/the_descent.md). |

![Trail map](output/trail_map.png)

## 1. Why this signal

| Property | Why it predicts an Alpic deal |
|---|---|
| **They already decided** | Shipping an official MCP server settles "should we be agent-ready?". No education cycle. |
| **They are paying the cost now** | Each issue is engineering time on undifferentiated infra: the line item Alpic replaces. |
| **Dated and attributable** | Timestamp, link and the employee carrying the thread. Website-visit intent data gives none of that. |
| **Maps to Alpic products** | OAuth / remote → MCP Cloud. "Use it in ChatGPT / Claude" → Skybridge + Studio. Tool misbehavior → Beacon audit. |

## 2. Where it is captured

| Source | What counts | How | Weight | Signals this run |
|---|---|---|---|---|
| **Loaded slope** (primary): GitHub | Issues and PRs on 392 org-owned MCP repos; requests for an MCP server or ChatGPT app on product repos; employees' MCP PRs | Search API, automated | 5 | 2,105 |
| **Fresh tracks**: changelogs | Dated MCP / agent launch in the window | v1: captured by fetch into `data/stations/`; collector in `agent_intent/stations.py` | 3 | 5 |
| **Lift line**: job boards (Greenhouse, Ashby, Lever) | Open role that will *own* a product MCP server or agent experience (internal-AI roles filtered out) | Same as above | 3 | 4 |

Honest scope: GitHub carries the volume. The two enrichers are small and hand-captured this run (the sandbox only reached GitHub), but they are what separate a busy repo from a company about to spend. When two or more fire on one account it is a **stacked slab**: Supabase, AssemblyAI (all three) and GitGuardian (two).

A watchlist of 18 travel, insurance and devtool APIs is scanned regardless of repo stars. That is how AssemblyAI (a 2-star MCP repo) was found.

## 3. The workflow

```
collect → qualify → score → find the person → verify → route → sequence → daily report
```

| Step | What it does |
|---|---|
| **Collect** | Every query runs over the full 30-day window; GitHub caps search at 1,000 results, so the window is bisected until each slice is complete. |
| **Qualify** | Organizations only, flagship repo 400+ stars, and MCP *consumers* (agents, IDEs, chat UIs, gateways), hyperscalers, protocol owners and MCP-hosting competitors removed. |
| **Score** | Per signal: weight × recency (12-day half-life) × engagement. Per company: diminishing returns, a breadth bonus, and **at most 2 signals per author**, so one prolific filer cannot make an account hot (this cap moved InfluxData from #5 to #40). Mapped to a 5-level danger scale. |
| **Find the person** | The employee carrying the thread, then `contacts.resolve`: real name and employment confirmed from signed commits (8 of 13 on a company domain), else a role fallback. |
| **Verify** | `enrichment/verified_leads.yaml`: a human confirms each contact and picks the signal; `build_leads.py` refuses any signal URL the pipeline did not capture. |
| **Route** | First chair (Tier A), Groomed run (Tier B), Base lodge (Tier C). Tier = heat + buyability: a team hand-rolling OAuth outranks a big company that will build in-house. |
| **Sequence + report** | Per-lead outreach card; daily Snow Report to Slack via GitHub Actions. |

**Danger levels**: Low < 3, Moderate 3 to 8, Considerable 8 to 18, High 18+, Extreme = a public trust or security incident. Fixed thresholds, so a level means the same thing every day. On Nov 26: 267 / 182 / 61 / 13 / 1 (Runpod).

![Snow Report](output/snow_report.png)

## 4. Leads (Nov 26, 2026)

| # | Run (danger) | Stations | Contact | Company | Lead signal | Buyer |
|---|---|---|---|---|---|---|
| 1 | First chair (High) | ■■■ | Harnoor Singh, top committer on assemblyai-mcp | AssemblyAI | OAuth sign-in can be knocked out for all users (Nov 21) | Agent Experience hiring manager |
| 2 | First chair (Extreme) | ■□□ | Donovan Clarke, Staff Front End Engineer | Runpod | Hosted MCP OAuth cannot act for team accounts (Nov 25) | Pardeep Singh, CTO |
| 3 | First chair (High) | ■□□ | Nagesh Bansal, Platform Engineer | SigNoz | A tool returns more than an MCP client accepts (Nov 17) | Ankit Nayan, CTO |
| 4 | First chair (High) | ■□□ | Scott Lovegrove, Engineer | Doist (Todoist) | Timeouts on large requests (Nov 18) | Gonçalo Silva, CTO |
| 5 | First chair (Considerable) | ■□□ | Quentin Bisson, Engineer | Giant Swarm | Re-audit of their own MCP OAuth library for the new spec (Nov 12) | Timo Derstappen, CTO |
| 6 | First chair (Considerable) | ■□□ | Fred Navruzov, ML / AI engineer | VictoriaMetrics | Stateless Streamable HTTP behind reverse proxies (Nov 11) | Aliaksandr Valialkin, CTO |
| 7 | First chair (Considerable) | ■□□ | Boris Tyshkevich, Engineer | Altinity (now part of EDB) | Roadmap to run inside ChatGPT and Claude (Nov 26) | Robert Hodges, CEO |
| 8 | Groomed run (High) | ■■■ | Barry Roodt, AI Tooling Engineer | Supabase | Hosted HTTP auth error points users to the wrong fix (Nov 22) | Head of AI (role) |
| 9 | Groomed run (High) | ■□□ | Ben Sully, Senior Software Engineer | Grafana Labs | Per-user identity and OAuth scopes (Nov 16) | Grafana Assistant product lead (role) |
| 10 | Groomed run (Considerable) | ■□□ | Gagik Amaryan, Developer | MongoDB | No Host / Origin validation on HTTP transport (Nov 18) | Director, developer tools (role) |
| 11 | Base lodge (High) | ■□□ | Jiří Spilka, AI Engineer | Apify | MCP-mature: a partner, not a hosting buyer | |
| 12 | Base lodge (Considerable) | ■□□ | Jason Stirnaman, docs engineer | InfluxData | Thin once capped (2 authors) | |
| 13 | Base lodge (Moderate) | ■□■ | Mathieu Bellon, Senior Product Manager | GitGuardian | Patched MCP image requested (Nov 24) + Principal AI Engineer role | |

Stations: ■ = fired, in the order GitHub · changelog · job post. Full why-now and links in [`output/final_leads.md`](output/final_leads.md).

**Reviewed and passed** (high auto-rank, not leads): PostHog (builds its own MCP analytics, so a competitor), Sentry (runs its own remote MCP at scale), WordPress and frappe (open-source projects, not SaaS buyers).

## 5. Outreach

| Tier | Sequence |
|---|---|
| **First chair** | Day 0 run Beacon on their server (the gate: nothing is sent before it) → D1 LinkedIn / X to the engineer, hand-written opener → D2 findings → D4 buyer on LinkedIn with the public evidence → D6 bump with the newest signal → D8 buyer business case + pilot → D12 last touch |
| **Groomed run** | Day 0 automated Beacon → D1 LinkedIn / X → D3 results + customer story → D6 buyer → D10 last touch |
| **Base lodge** | Nurture; promoted the day a second source fires |

Rules: never pitch inside their GitHub issue. Commit emails confirm who someone is and where they work; they are never stored or emailed (GitHub's Acceptable Use Policies forbid using its data for unsolicited email). Email, when used, comes from a validated enrichment provider, with an opt-out. Full playbook: [`OUTREACH.md`](OUTREACH.md).

## Run it

```bash
pip install -r requirements.txt
export GITHUB_TOKEN=...            # any token with public read
python run.py --as-of 2026-11-26   # collect → score (~15 min cold, seconds when cached)
python build_leads.py              # verified leads + outreach cards
python snow_report.py              # daily digest (set SLACK_WEBHOOK_URL to post)
python trail_map.py                # trail map (needs Chrome for the PNG)
```

## Next steps and known limits

- **Automate the enrichers** where ATS and changelog hosts are reachable; add MCP Registry and npm / PyPI `*-mcp` publishes.
- **CRM + enrichment**: push stacked slabs and level-ups to the CRM as tasks; Apollo for buyer emails and sequences.
- **Learning loop**: track reply, meeting and pilot rate per source and re-weight `config.yaml` monthly.
- GitHub only sees companies that build in public; closed-source SaaS shows up through the enrichers instead.
- Outside security sweeps can look like demand (AssemblyAI's November issues are mostly from researchers). The per-author cap limits the score impact; the why-now says who filed them.
