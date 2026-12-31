# Agent team design doc

December 31, 2026

## What it is

Agent team turns a ticket written in plain English into a tested code change, with proof that a non-coder can check.

AI writes code quickly, but someone still has to find out whether it works. Here, the agent that writes the code never gets the last word. A different agent writes a test for each requirement, and ordinary code runs that test on the old version and the new one. A person decides whether to merge.

## Multi-agent orchestration

Every ticket goes through the same five steps, in the same order. Small features skip Investigate.

```mermaid
flowchart TD
  T[Triage: agree what done means] --> I[Investigate: prove the bug, or design a larger change]
  T -. risky guess .-> O[Stop and ask the owner]
  I --> M[Implement: write a test, then the change]
  M --> V[Verify: checks, QA, review, before and after]
  V -- failed, up to three rounds --> M
  V --> P[Pull request: a person reads the proof and merges]
```

QA and the reviewer can send work back only with a script that shows the problem. The referee reruns that script itself before acting on it.

### Who is in charge

The orchestrator is ordinary Python code (`team.py`), not an agent. It decides who works next, what they are told, and whether their work counts.

Agents never talk to each other. Each turn is a new process with an empty memory, and everything it knows comes from the orchestrator. That keeps one agent's mistake or bad reasoning from quietly spreading to the next.

### How it picks the team

The product manager's plan says whether the ticket is a bug, which sides of the app it touches, and about how many files will change. Code then picks the route:

- **Bug:** QA must make it happen in the untouched app before anyone changes code.
- **One side of the app, up to 10 files:** one engineer builds it.
- **Anything larger:** the architect writes a design, the backend agent builds, then the frontend agent builds against the restarted app.

Agents run one at a time, because each needs the last one's finished work. The app's own checks run up to four at once.

### What gets handed over

Agents must answer in a fixed JSON format, so the orchestrator reads fields instead of guessing from prose. Code changes stay in a shared copy of the app.

| Agent | Is given | Must hand back |
| --- | --- | --- |
| Product manager | The ticket | Requirements, each with a quote from the ticket, plus open decisions and risks |
| Architect | The requirements | A written design that passes format checks |
| Developers | Requirements, design, and any proven bugs | Code changes, a summary and their assumptions |
| QA | Requirements, the code changes, and the running app | A result for each requirement, a proof script, and bugs with scripts |
| Reviewer | Requirements and the code changes | Bugs with scripts, and notes |

### Gates between steps

Code checks each handover, and an agent cannot argue its way past it:

- A requirement that does not quote the ticket is dropped.
- A guess that could affect money, records or privacy stops the run and asks the owner.
- A bug can send work back only if its script fails when the orchestrator runs it.
- A script that only reads the source text, and never runs the app, does not count.
- A requirement is proven only if its script fails on the old version and passes on the new one.

### When something fails

Failed work goes back to the developers with the exact error or bug script. Only building and verifying run again; the plan and design are kept. Before the third and last round, developers must write down the assumption both failed attempts shared and test it. If that round fails too, the run stops and tells the owner what is left.

### Memory, limits and access

- **Saved progress:** every finished step is written to `state.json`, so a run that stops for a question or a crash continues from there.
- **Limits:** $25 a ticket and $6 an agent turn at API prices, and 40 minutes a turn.
- **Access:** each role has its own list of tools and folders. The product manager can only read, developers can edit only their side of the app, and QA and the reviewer can edit only the test folder.
- **Activity log:** every action goes into `events.jsonl`, which the control room shows live.
- **Lessons:** after a run with fixes, a coach agent may suggest a rule for next time. It is used only if the owner approves it.

### A real run

The sample ticket "Show which invoices are late" touched both sides of the app, so it used the full team. All 5 requirements were proven in one round. It took 6.4 minutes and $2.49 at API prices.

| Order | Agent | Time |
| --- | --- | --- |
| 1 | Product manager | 21 s |
| 2 | Architect | 38 s |
| 3 | Backend | 54 s |
| 4 | Frontend | 90 s |
| 5 | QA | 135 s |
| 6 | Reviewer | 19 s |

The rest of the time went to code: starting the app, running checks, and testing the old and new versions.

## What each part does

The agents share one model, Claude Opus 5.6, and differ in instructions, tools and which folders they may edit.

| Agent | Job |
| --- | --- |
| Product manager | Turns the ticket into requirements that quote it, and asks when a guess would be risky |
| Architect | Designs larger changes that touch both the server and the page |
| Backend and frontend | Write their side of a larger change |
| Engineer | Writes the whole change when the ticket is small |
| QA | Proves bugs, uses the running app and writes the proof script |
| Reviewer | Reads the change and looks for what the tests miss |

Everything around the agents is ordinary code.

| Part | File or folder | What it does |
| --- | --- | --- |
| Referee | `team.py` | Decides who works next, sends failed work back, handles git and GitHub |
| Agent runner | `lib/agents.py` | Starts each agent with its own tools and spending limit |
| Rules | `lib/rules.py`, `lib/witness.mjs` | Reject requirements that do not quote the ticket and proof that ran nothing |
| Before and after | `lib/proof.py` | Runs the proof script on both versions |
| Databases | `lib/databases.py` | Starts empty test databases, from this computer or Docker |
| Sandbox | `lib/sandbox.py` | Limits what agent commands can read, write and reach |
| Control room | `panel/`, `lib/panel.py` | The web page for tickets, questions and evidence |
| Agent instructions | `roles/` | One short text file per agent |
| Public site | `site.html`, `lib/site.py`, `docs/` | A read-only copy of one finished run that anyone can open |
| Sample apps | `examples/`, `projects/` | Invoices and payments, with settings and made-up data |

## How it was built

The referee is Python with no framework. The control room is React and TypeScript, built with Vite. Proof scripts are JavaScript and drive a real browser through Playwright. The agents run through Claude Code’s command line.

Four choices shaped the design:

- **Code is in charge, not an agent.** An agent can forget a step or talk itself into skipping it. The referee runs the same steps every time.
- **Proof has to run something.** Early on, some “proof” only searched the source text. A script now counts only if it opens a connection, loads the app’s code or starts a program.
- **Small tickets get a small team.** One engineer handles a change on one side of the app, up to about ten files. The full team costs more and is saved for bigger work.
- **Fixes stay fixed.** When a person accepts a bug fix, its test runs on every later ticket for that app.

## Safety

- Agents work on a copy of the app with made-up data. The original is never touched.
- Their commands run in the macOS sandbox. They can write only in that copy and reach only its own test services.
- The rest of the home folder is closed to those commands, including the file that holds the Jira token.
- Package installs can reach the internet, with install scripts turned off.
- Agents never use git, GitHub or Jira. The referee does, and it asks before opening a pull request.
- Each ticket stops at $25 of usage at API prices, or after three rounds of fixes.

## Results and limits

The team does not write better code than a single AI agent. What it adds is proof from someone other than the author.

- **Proof:** on the payments app, the proof script caught 7 of 7 planted bugs, including paying twice, and passed the correct version. This was one script on one app, with bugs chosen by the builders.
- **Code:** on one ticket for monthly transfers, the team and a single agent both passed 21 of 21 hidden checks. The team cost $4.23 at API prices and the single agent $0.90, one try each.

It runs on a Mac today and needs a Claude Code account. It works with Node and Python apps that use Postgres, Redis, SQLite or files. MySQL and MongoDB are written to run through Docker but have not been tested with a real Docker yet. It does not yet run on Linux or Windows, or support apps that need secrets or the internet to start. No one outside the project has used it yet.
