# Alpic agent-intent outbound

Finds the B2B SaaS and devtool teams who, **this month**, are visibly struggling to make their product usable by AI agents, and turns them into leads with a named contact, a dated public signal and a reason to talk now.

Run of **2026-11-26** (window Oct 27 to Nov 26): 25,258 agent-related GitHub threads scanned, 1,781 kept across 520 qualifying companies (plus their employees' MCP pull requests), 30 ranked accounts, **11 verified leads** in [`output/final_leads.csv`](output/final_leads.csv).

![Trail map](output/trail_map.png)

## 1. The intent signal

**"Shipped but stuck":** a company already publishes an official MCP server, and in the last 30 days its users (or its own team) are filing issues about hosting, OAuth, remote transport, client compatibility or tool behavior.

Why this is the best predictor that a company needs Alpic:

| Property | Why it matters |
|---|---|
| **They already decided** | Shipping an official MCP server means "should we be agent-ready?" is settled. No education cycle. |
| **They are paying the cost now** | Every issue is engineering time spent on undifferentiated infra (OAuth, transport, multi-client quirks). That is the line item Alpic replaces. |
| **It is dated and attributable** | GitHub gives the timestamp, the link and the employee who is carrying the thread. Website-visit intent data gives none of that. |
| **It maps 1:1 to Alpic products** | OAuth/remote issues → MCP Cloud. "Use it in ChatGPT/Claude" → Skybridge + Studio. Tool misbehavior → Beacon audit. Docs/llms.txt → Agent Readiness. |
| **It is public demand** | Their own users are asking. That is the strongest internal argument a champion can bring to a budget owner. |

### Where it is captured

GitHub, through the search API: the place devtool and B2B SaaS users ask for agent support in public. Five signal families, weighted by how directly they map to an Alpic sale:

| Family | Captured from | Weight |
|---|---|---|
| `mcp_server_pain` (primary) | Fresh issues in org-owned MCP server repos (387 discovered this run) | 5 |
| `chat_app_request` | Issues asking for ChatGPT app / Claude connector / Apps SDK / MCP Apps | 5 |
| `agent_access_request` | Issues asking a product for an MCP server, remote or hosted MCP | 4 |
| `mcp_build` | MCP pull requests authored by company employees (checked per account) | 4 |
| `agent_readiness` | llms.txt, agent-friendly docs, agent readiness issues | 2 |

## 2. The workflow

```
collect ─► qualify ─► score ─► contact ─► explain ─► verify
```

1. **Collect** (`pipeline.collect`): every query runs over the full window. The search API caps results at 1,000, so the window is **bisected automatically** until each slice is fully retrievable.
2. **Qualify** (`pipeline.qualify`): keep organizations (not personal accounts) whose flagship repo has 400+ stars, then drop **MCP consumers** (agents, IDEs, chat UIs, gateways). Their MCP issues are about calling tools, not offering a product. Hyperscalers, protocol owners, MCP-hosting competitors and directories are excluded in `config.yaml`, plus a short, recorded QA list (`reviewed_exclude`).
3. **Score**: per signal `weight x recency decay (12-day half-life) x engagement (reactions + comments)`, summed per company with diminishing returns, boosted for breadth across signal families, for an employee visibly engaged, and for an existing official MCP repo.
4. **Contact**: the employee carrying the topic: author, assignee or commenter with OWNER / MEMBER / COLLABORATOR status, plus authors of the company's own MCP pull requests. Fallback: top committer on the MCP repo.
5. **Explain**: a generated why-now from the evidence (count, latest thread, outside vs internal demand, existing server).
6. **Verify** (`build_leads.py` + `enrichment/verified_leads.yaml`): a human-in-the-loop layer confirms each contact's identity and role on their public profile and picks the most Alpic-relevant signal. The script refuses to build a lead whose signal URL is not in the pipeline output, so nothing is hand-typed.

**Tier vs score.** Score measures heat. Tier adds buyability: a hot signal at a 500-engineer company that will build in-house (Grafana, MongoDB) lands in Tier B, a slightly cooler one at a team that is visibly hand-rolling OAuth (Giant Swarm) lands in Tier A. Apify is Tier C because it is MCP-mature: a partner, not a hosting buyer.

## 3. Agent Avalanche Forecast

Avalanche forecasters rate danger on a 5-level scale. The "snowpack" here is agent demand piling up on a company's MCP surface until something breaks in public. Every qualifying account gets a level (`agent_intent/forecast.py`):

| Level | Account score | Meaning | Accounts on Nov 26 |
|---|---|---|---|
| Low | < 3 | A quiet request or two | 264 |
| Moderate | 3 to 8 | Steady demand on their MCP surface | 182 |
| Considerable | 8 to 18 | Auth, hosting or client issues piling up | 61 |
| High | 18+ | Users and team visibly fighting the infra | 12 |
| Extreme | incident | A public trust or security slide (20+ reactions, or a security thread with traction) | 1 (Runpod) |

Thresholds are fixed in `config.yaml` (calibrated on this run: Moderate about top 50%, Considerable top 15%, High top 3%), so a level means the same thing every day.

**Daily Snow Report** (`snow_report.py`, scheduled in `.github/workflows/snow-report.yml` for weekday mornings): posts to Slack what changed overnight. Avalanche warnings, level changes since yesterday, "fresh powder" (new MCP issues and pull requests in the last 24h, split into **users** (demand, the strongest buying signal) and **team** (they are building it themselves), with user-driven accounts listed first), and the verified contact to message. It also writes Markdown, Slack Block Kit JSON and an HTML card, and keeps a daily snapshot in `output/history/`. On the first run, yesterday is replayed from the same signals with the clock set back 24h, so the report shows real movement from day one (Altinity jumped Low to Considerable on Nov 26 when it posted its ChatGPT / Claude roadmap).

**Trail map** (`trail_map.py`): one pixel mountain, one run per verified lead, colored by danger level, generated from `final_leads.csv`. HTML plus a PNG for the README, posts and the deck.

## 4. Leads (run of 2026-11-26)

See [`output/final_leads.md`](output/final_leads.md) for the full table with why-now, and [`output/final_leads.csv`](output/final_leads.csv) for the CRM-ready version (supporting signals, social handles, buyer to multithread).

## 5. Outreach

Channel and sequence per tier in [`OUTREACH.md`](OUTREACH.md). Short version: engineer first via X DM or LinkedIn, opening with their own GitHub thread and a free deliverable (Agent Readiness scan, or their open-source server deployed on Alpic Cloud with OAuth on), then the budget owner on LinkedIn with the public demand evidence, within 48 hours of the signal.

## Run it

```bash
pip install -r requirements.txt
export GITHUB_TOKEN=...            # any token with public read
python run.py                      # ~15 min cold (search API: 30 req/min), seconds when cached
python run.py --as-of 2026-11-26   # replay a past window
python build_leads.py              # final verified list, with danger levels
python snow_report.py              # daily digest (set SLACK_WEBHOOK_URL to post)
python trail_map.py                # output/trail_map.html + .png (needs Chrome for the PNG)
```

Outputs in `output/`: `signals_raw.csv`, `signals_qualified.csv`, `leads.csv` (auto-ranked), `final_leads.csv` / `.md` (verified), `forecast.csv` (every account with its level), `snow_report.*`, `trail_map.*`, `history/`.

## Productionizing

- **Schedule**: the Snow Report Action already runs daily. Next step: push new or re-heated accounts (level up, or Considerable+ with fresh powder) to the CRM as tasks.
- **Enrichment**: replace the manual profile check with a Clay waterfall (GitHub login → LinkedIn → validated work email), plus a buyer lookup by title.
- **More sources**, same scoring: the official MCP Registry (new `io.github.*` entries), npm/PyPI `*-mcp` publishes, Hacker News launches, job posts that mention MCP or agent experience, and companies submitting servers to MCP directories. These were blocked from the environment this run happened in, so they are left for v2 rather than faked.
- **Learning loop**: log reply, meeting and pilot rate per signal family, re-weight `config.yaml` monthly.

## Known limits

- GitHub only sees companies that work in public. Closed-source SaaS shows intent elsewhere (registry entries, job posts, docs changes).
- `author_association` misses employees with private org membership, so a few contacts fall back to the committer heuristic. Verification catches it (Grafana's auto-pick was swapped for the maintainer).
- A handful of search slices on very busy days return 99.5% of results (the API's own 1,000 cap at day granularity). Logged in the run output.
