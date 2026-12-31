# Agent Team: design doc and demo guide

Agent Team is a group of AI agents that work a ticket together, the way a small software team would. You write what you want in plain English. They plan it, build it and test it, and you get back a code change with proof that it works.

The part I care most about is how the agents are coordinated, so that comes first. After that is everything you need to run the demo, then how the rest is built.

**Links**

- Source code: https://github.com/sachinudeshi22-alt/agent-team
- Open your own copy online: https://codespaces.new/sachinudeshi22-alt/agent-team
- Download the whole codebase: https://github.com/sachinudeshi22-alt/agent-team/archive/refs/heads/main.zip

## Multi-agent orchestration

There are six main roles: product manager, architect, backend, frontend, QA and reviewer. Small tickets use a single engineer instead of the architect, backend and frontend.

None of them is in charge. A Python program, `team.py`, runs the whole thing. It picks who goes next, tells them what they need to know, and checks what they hand back.

I did it that way because an AI manager can forget a step or talk itself into skipping one. Code runs the same steps every time.

```mermaid
flowchart TD
  T[Triage: agree what done means] --> I[Investigate: prove the bug, or design a larger change]
  T -. risky guess .-> O[Stop and ask the owner]
  I --> M[Implement: write a test, then the change]
  M --> V[Verify: checks, QA, review, before and after]
  V -- failed, up to three rounds --> M
  V --> P[Pull request: a person reads the proof and merges]
```

### The agents never talk to each other

Each turn starts a brand new process with no memory of the others. Everything an agent knows comes from `team.py`. If one agent gets something wrong, its reasoning doesn't leak into the next one.

### Picking the team

The product manager reads the ticket and says whether it's a bug, which sides of the app it touches, and roughly how many files will change. Code picks the route from that:

| Ticket | What happens |
| --- | --- |
| A bug | QA has to make it happen in the untouched app before anyone changes code |
| One side of the app, up to 10 files | One engineer builds it |
| Anything bigger | The architect writes a design, backend builds, then frontend builds on top of that |

Agents go one at a time, because each one needs the finished work of the one before.

### Handing work over

Every agent has to answer in a fixed JSON format, so the program reads fields instead of guessing at paragraphs.

| Agent | Gets | Hands back |
| --- | --- | --- |
| Product manager | The ticket | Requirements that quote the ticket, open decisions, risks |
| Architect | The requirements | A written design that passes format checks |
| Developers | Requirements, design, proven bugs | Code, a summary, their assumptions |
| QA | Requirements, the change, the running app | A result and a test for each requirement, plus any bugs |
| Reviewer | Requirements and the change | Bugs with scripts, and notes |

### Checks between steps

- A requirement that doesn't quote the ticket gets dropped.
- A guess that could affect money, records or privacy stops the run and asks the owner.
- QA and the reviewer can only send work back with a script that shows the bug. `team.py` runs that script itself first.
- A script that only reads the source code doesn't count. It has to run something.
- A requirement counts as proven only when its test fails on the old version and passes on the new one.

### When something fails

The work goes back to the developers with the exact error. Only building and testing run again; the plan and design stay. There are three rounds at most. Before the last one, the developers have to write down what both failed tries assumed and test that. If it still fails, the run stops and says what's left.

### State, limits and access

- Every finished step is saved in `state.json`, so a stopped run picks up where it left off.
- A ticket stops at $25 of usage at API prices, and one agent turn at $6 or 40 minutes.
- Each role has its own tools and folders. The product manager can only read. Developers can only edit their side. QA and the reviewer can only edit the test folder.
- Everything an agent does is logged in `events.jsonl`, which is what the control room shows live.

### What a real run looked like

The ticket was "Show which invoices are late". It touched both sides of the app, so it used the full team. All 5 requirements were proven in one round, in 6.4 minutes.

| Agent | Time |
| --- | --- |
| Product manager | 21 s |
| Architect | 38 s |
| Backend | 54 s |
| Frontend | 90 s |
| QA | 135 s |
| Reviewer | 19 s |

The rest was `team.py` starting the app, running checks, and testing the old and new versions.

## Running the demo

### What you need

- A GitHub account. Codespaces has a free monthly allowance that is plenty for this.
- A Claude account that includes Claude Code. The agents run on your account, and this ticket used about $2.50 of usage at API prices.
- A browser. Nothing gets installed on your computer.

### Setup, before you record

1. Open https://codespaces.new/sachinudeshi22-alt/agent-team and press **Create codespace**. The first time takes several minutes.
2. The terminal at the bottom asks you to sign in to Claude. Open the link, approve, and paste the code back.
3. The control room opens in a new tab. If it doesn't, open the **Ports** tab and click the globe next to 4777.
4. Open **Tickets**, pick "Show which invoices are late", and press **Start work**. Let it finish once so you have a completed run to show.

When you're done, stop the codespace at https://github.com/codespaces so it doesn't use up your free hours.

On a Mac you can run it locally instead. The [README](README.md) has the steps.

### A 25-second script

A full run takes 6 or 7 minutes, so record it once and cut it down.

| Time | Show | Say |
| --- | --- | --- |
| 0 to 5 s | The ticket | "I write what I want in plain English." |
| 5 to 14 s | The **Team** page while it runs | "Six agents take it from there. Code decides who goes next, not another AI." |
| 14 to 21 s | The ticket's **Result** tab | "QA tests every requirement on the old version and the new one." |
| 21 to 25 s | The passed requirements | "If the test didn't fail before, it doesn't count as proof." |

The **Activity** tab lists every step each agent took. It's the best thing to open if someone asks how the orchestration works.

### Questions you might get

- **Is it better than one AI?** Not at writing code. On one ticket we compared, both passed all 21 hidden checks and the team cost more. What it adds is a test from someone other than the author.
- **Why not have an AI manager?** Code can't skip a step or be talked out of a check.
- **What if the agents are wrong?** A person still reads the proof and decides whether to merge.
- **Can it run on my own app?** Yes, for Node and Python apps: `python3 team.py add`. The README covers it.

### If something goes wrong

- **"Not signed in":** run `bash .devcontainer/start.sh` in the terminal.
- **The page won't load:** run `python3 team.py panel`, then open port 4777 from the Ports tab.
- **A run stopped:** open the ticket. It says why, and **Continue** picks up from the last finished step.

## What each part does

| Part | Where | What it does |
| --- | --- | --- |
| Orchestrator | `team.py` | Decides who works next, sends work back, handles git and GitHub |
| Agent runner | `lib/agents.py` | Starts each agent with its own tools and spending limit |
| Rules | `lib/rules.py` | Throws out requirements and bug reports that don't hold up |
| Proof | `lib/proof.py` | Runs the tests on both versions |
| Databases | `lib/databases.py` | Starts empty test databases |
| Sandbox | `lib/sandbox.py` | Limits what agent commands can read, write and reach |
| Control room | `panel/`, `lib/panel.py` | The web page |
| Agent instructions | `roles/` | One short text file per agent |
| Sample apps | `examples/`, `projects/` | Invoices and payments, with made-up data |

## Tech stack

- Python for the orchestrator, with no framework
- Claude Code to run the agents, on Claude Opus 5.6
- React, TypeScript and Vite for the control room
- Playwright to drive a real browser in tests
- Postgres or Redis for apps that need a database
- Git and GitHub for branches and pull requests

## Safety

- Agents work on a copy of the app with made-up data.
- Their commands run in a sandbox. They can write only in that copy and reach only its own test services. On a Mac that's the built-in sandbox. On Linux it's bubblewrap plus a firewall.
- Package installs can reach the internet, with install scripts turned off.
- Agents never touch git, GitHub or Jira. `team.py` does, and it asks before opening a pull request.

## What it can't do yet

- MySQL and MongoDB are written but haven't been tested with a real Docker.
- It doesn't run directly on Windows. Use the online version there.
- Apps that need secrets or the internet to start aren't supported.
- We've only measured it on a few tickets, on our own sample apps.
