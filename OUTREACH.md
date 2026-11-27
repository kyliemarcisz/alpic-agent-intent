# Outreach playbook: avalanche control

Avalanche control teams trigger small, safe slides on purpose before a big one buries the run. Outreach here works the same way: reach the team while the pain is small and dated, before it becomes a public incident or a hand-rolled infra project. Per-lead cards with generated openers: [`output/the_descent.md`](output/the_descent.md).

The workflow tells us **who** is feeling the agent problem and **what** they are stuck on, in public, with a date. The outreach reuses that evidence. Nothing is a cold pitch: every touch opens with their own GitHub thread.

## Principles

1. **Lead with their signal, not our product.** First line quotes the issue or PR they are dealing with.
2. **Give before asking.** Touch 1 is a free deliverable: an Alpic Agent Readiness scan of their docs and MCP server, or a working remote deployment of their existing open-source server.
3. **Engineer first, buyer second.** The person in the thread validates the pain. The buyer (VP Eng, Head of Platform, Head of DevRel, or the AI/agents PM) signs. We reach the buyer only once we have something the engineer found useful.
4. **Never pitch inside their GitHub issue.** Fine to answer a technical question in the thread if we genuinely can, with no link. Selling there burns trust with the whole community.
5. **Speed is the edge.** Signals decay with a 12-day half-life in the score, and the sequence starts within 48 hours.
6. **Stacked slabs jump the queue.** Two or more stations (Loaded slope, Fresh tracks, Lift line) on one company start control work the same day, whatever the tier. Open with the most recent station: a Lift line opener names the role the hire will own; a Fresh tracks opener names the launch date.
7. **The Snow Report sets the day's queue.** Extreme = reach out today (and only with help, never "saw your incident"). A level-up to High or Considerable starts the sequence for that account. Fresh powder on an account already in sequence becomes the next touch's opening line. Fresh powder from **users** means "your customers are asking": lead with their demand. From the **team** means "you are building this now": lead with what they can skip.

## Channel by contact type

| Contact type | Primary channel | Why |
|---|---|---|
| Engineer / maintainer in the thread | X DM (if they post), then email | Devtool engineers live on X and GitHub; LinkedIn InMail gets ignored |
| Founder at a seed to Series B devtool | X DM + LinkedIn connect | Founders read DMs, and there is no buying committee |
| VP Eng / Head of Platform / Head of DevRel | LinkedIn connect, then email | Clear owner of the build-vs-buy decision |
| AI / agents PM | LinkedIn + email | Owns "be present in ChatGPT and Claude" |

Commit emails are used only to confirm identity and employment (`contacts.resolve`). They are never stored or emailed: GitHub's Acceptable Use Policies forbid using its data for unsolicited email, and several of these leads are in the EU (GDPR). First touch is LinkedIn or X; email, when used, comes from an Apollo lookup with validation and carries an opt-out.

**No name on the GitHub profile?** The signal belongs to the account, so it is never dropped. Ladder, about 10 minutes, stop at the first hit: (1) name and employer confirmed from signed commits (automated), (2) the same handle on npm, PyPI, X, Discord, (3) launch-post byline, CODEOWNERS, release notes, (4) Apollo lookup, (5) switch to the role: the Lift line hiring manager or a title search, (6) the company's community Discord or Slack, or a helpful no-pitch answer in the thread. The opener still cites their thread; without the engineer, it goes to the buyer as account-level evidence.

## The descent: First chair (Tier A: score + team already engaged)

Founder-led or GTM-engineer-led, fully custom, 12 business days.

| Day | Channel | To | Touch |
|---|---|---|---|
| 0 | (internal) | | **Lift ticket**: if their MCP server is public, run Beacon on it (Beacon only audits servers that don't require sign-in). If it's open source, deploy a copy on Alpic Cloud and run Beacon there. Paste the top finding in the `beacon_finding` column of `output/approve.csv`; leave it blank if neither works. |
| 1 | X DM or LinkedIn message | Engineer | The approved first message: Beacon-led if a finding was pasted, otherwise issue-led (their problem in plain words + the link). Messages run 270 to 370 characters, so send them as a DM or a LinkedIn message after connecting; a LinkedIn connection note caps at 300, so drop the link there. |
| 2 | Email | Engineer | If Beacon ran: the full report and screenshots, plus the live endpoint URL if we deployed a copy. If not: how Alpic handles the layer their issue is about. Single CTA: "worth 15 min?" |
| 4 | LinkedIn connect | Buyer | "Your users filed N agent-access requests this month (links). We helped TwelveLabs and Bitmovin get live in ChatGPT and Claude without building infra." |
| 6 | Email | Engineer | Short bump with one new datapoint (e.g. how their server scores vs a competitor's) |
| 8 | Email | Buyer | Business case: agent traffic analytics, ChatGPT/Claude directory distribution, time saved vs hand-rolled OAuth + hosting. Offer a 2-week pilot |
| 12 | Email | Both | **Last chair**, close the loop: "leaving the endpoint up until Friday, then I'll take it down" |

## The descent: Groomed run (Tier B)

Semi-personalized: same structure, the scan is automated (Beacon / scanner output dropped into the template), no custom deployment.

| Day | Channel | Touch |
|---|---|---|
| 1 | X DM or LinkedIn | Reference their thread + offer the scan |
| 3 | Email | Scan results + one Alpic customer story that matches their category |
| 6 | LinkedIn | Buyer touch with the demand evidence |
| 10 | Email | **Last chair**: invite to Alpic office hours on remote MCP + OAuth, or a Skybridge workshop |

## Base lodge (Tier C) and everyone else

Nurture: follow on X, add to a "remote MCP and ChatGPT apps" newsletter segment, retarget on LinkedIn. Re-score weekly: they move to A or B the moment a second signal lands.

## Message map by signal family

| Signal family | Their pain | Alpic angle | Proof point |
|---|---|---|---|
| `mcp_server_pain` | Shipped a server, now fighting OAuth, remote transport, client compatibility | MCP Cloud: managed remote hosting, OAuth, versioning, analytics; Beacon audit | "Deploy from your repo, get a live HTTPS endpoint" |
| `chat_app_request` | Users want them inside ChatGPT / Claude | Skybridge + Studio, directory submission | kiwi.com: first app live in the Claude connector directory |
| `agent_access_request` | Users ask for an MCP server that does not exist yet | Studio builds it, MCP Cloud runs it | TwelveLabs, Bitmovin (devtool analogs) |
| `mcp_build` | Team is hand-building MCP infra right now | Skip the undifferentiated infra, keep the tool logic | Time to first remote endpoint |
| `agent_readiness` | Docs are not readable by agents (llms.txt etc.) | Agent Readiness scanner + agent-traffic analytics | Scan score before / after |

## Measurement

Track per signal family: reply rate, meeting rate, pilot rate. After 4 weeks, re-weight `config.yaml` with the observed conversion, so the scoring learns which signal actually predicts revenue.
