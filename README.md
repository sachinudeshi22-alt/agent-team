# Agent team

A Jira ticket goes in. A tested pull request comes out, with proof a non-coder can check. What you say about it goes back in.

[![Watch the demo](demo/poster.png)](demo/agent-team-demo.mp4)

The demo replays a real run, sped up. Open `demo/index.html` to present it: space plays and pauses, the arrow keys change step.

[DESIGN.md](DESIGN.md) explains how the agents are orchestrated, what each part does and how it was built.


## Try it online

[![Open in GitHub Codespaces](https://github.com/codespaces/badge.svg)](https://codespaces.new/sachinudeshi22-alt/agent-team)

You get your own copy in the browser, with nothing to install. Sign in with your own Claude account when it asks, then start a ticket. The first setup takes several minutes.

## Set up on a new Mac

You need [Claude Code](https://claude.com/claude-code) signed in, Python 3, Node, Google Chrome, Postgres or Docker for apps that use a database, and `gh` signed in to open pull requests.

```bash
npm ci
python3 -m venv .venv && .venv/bin/pip install mcp-atlassian==0.25.2   # only for Jira
```

Two sample apps are included, each with a ticket ready to run:

- **invoices**, a small web app. `python3 team.py run INV-1` adds a "Late" label.
- **payments**, an API that sends money through a stand-in bank. `python3 team.py run PAY-1` adds automatic monthly transfers, a harder one.

They are copied from `examples/` to `workspaces/` the first time you run anything. Add your own app with `python3 team.py add`, below.

## Open the control room

```bash
python3 team.py panel    # then open http://localhost:4777
```

- **Needs you** is the first page: questions to answer, problems, and finished work to review.
- **Tickets** shows every ticket and which of the five steps it is on. Open one for the proof behind each requirement, each agent's steps, and the code.
- **Team** shows who is working and what each agent last worked on.
- **Projects** lists each app's checks and lessons.

You can write a ticket, start, stop, continue, answer, accept or ask for changes there. Opening a pull request asks you first and shows which repository gets it and who can see it. The page only works on the computer it runs on. Closing it does not stop a run.

## Work a ticket from the terminal

```bash
python3 team.py run INV-1               # tickets/INV-1.json if it exists, otherwise the Jira ticket
python3 team.py run INV-1 --resume      # continue after a stop
python3 team.py open-pr INV-1           # push and open (or update) the pull request, asks first
python3 team.py revise INV-1 "what to change"   # or leave the words out to use your pull request comments
python3 team.py sync                    # read your merges, closes and comments from GitHub
python3 team.py verdict INV-1 accepted  # or: rejected "why". Merging on GitHub and running sync does the same
python3 team.py report                  # rebuild runs/track-record.html
python3 team.py draft invoices "an idea"       # the product manager writes tickets
python3 team.py send tickets/DRAFT-1.json ABC   # create one in Jira project ABC
```

To use Jira, copy `.env.example` to `.env` and fill it in. Agents cannot read that file.

## Add another app

```bash
python3 team.py add ~/code/my-app my-app APP    # or an https:// git address
```

This copies the app's committed files, has an agent work out how to install, start and check it, and then proves that by doing it. Settings are saved in `projects/my-app/project.json` only if everything passes. Tickets named `APP-1` then go to that app.

If the app needs data to be worth looking at, put invented data in `projects/my-app/seed.sql` (Postgres), or put files in `projects/my-app/seed/`, which are copied to `.tmp/seed/` before the `reset` commands run.

Works on a Mac, or online in GitHub Codespaces: Node and Python apps, websites, APIs and command-line tools.

| Database | How it runs | Tested |
|---|---|---|
| SQLite or files | Nothing to set up | Yes |
| Postgres | Your installed copy, or Docker | Installed copy only |
| Redis | Your installed copy, or Docker | Installed copy only |
| MySQL, MongoDB | Docker | Not yet with a real Docker |

An app can use several at once: list them in `databases` in its `project.json`. Each starts empty, can only be reached from this computer and is thrown away after the run.

Not yet: Windows without Codespaces, starting the app itself from its Dockerfile, apps that need secrets or the internet to start, apps with their own `qa` folder.

## How a ticket moves

1. **Triage.** Code checks that the untouched app is healthy. The product manager decides whether the ticket is a bug or a feature and writes acceptance criteria. Each must quote the ticket. If the ticket can be read two ways, code decides what happens: a guess that could get money wrong, lose records or show someone the wrong data stops the run, and you get all the questions at once with options. After you answer, it carries on from the plan it already had. Any other guess goes ahead and is listed in the pull request.
2. **Investigate.** For a bug, QA makes it happen in the untouched app and proves it with a script. If nobody can, nothing is changed and the run asks you. For a bigger change, the architect designs it. A small feature skips this step.
3. **Implement.** Test first, then the change. One engineer takes a ticket on one side of the app, up to about ten files. Otherwise the architect writes a design both sides build from, then backend, then frontend.
4. **Verify.** Code runs lint, tests and build, and reruns the bug script. QA uses the running app and takes screenshots. If the change touches money, dates, repeats, access or deleting, QA must try to break it there, and the pull request says what was tried. The reviewer reads the diff. Anything that fails goes back to Implement. Last, **proof**: QA leaves one script that can check each requirement by itself, and code runs it on the new version and on a throwaway copy of the old one. The pull request says which requirements failed before and pass now, and which rest only on QA's word.
5. **Pull request.** You press the button in the control room (or run `open-pr`). While the control room is open it looks at GitHub every five minutes. Failed checks and your comments land in the Inbox, and one click sends them to the team. Merging is yours.

QA and the reviewer can only send work back with a script that reproduces the bug, which code reruns from its own copy. After three rounds, or when an agent needs a decision, the run stops and asks on the ticket.

## Checking a change somebody else wrote

```bash
python3 team.py check APP-7 their-branch
```

For a change written by a person or another AI. The branch must already be in `workspaces/NAME`. The team reads the ticket and the old app, then tests a copy of the branch. It asks nothing, fixes nothing and leaves their branch alone. `runs/APP-7/check.md` says which requirements are proven, what is broken with a script that shows it, and which choices the author made that the ticket left open. If their change breaks a requirement, the reviewer does not run.

## The feedback loop

1. **You say what is wrong**, with `revise` or as comments on the pull request. Only comments from your own GitHub account count.
2. **It is proven first.** QA writes a script that shows the problem before anyone fixes it. What only a person can judge is listed for you.
3. **It is fixed and checked again**, by the full pipeline, on the same branch.
4. **It cannot quietly come back.** Once you accept the ticket, the scripts for its bugs run on every later ticket for that app.
5. **The team may propose a lesson** (at most two). None is used until you approve it: `python3 team.py lessons invoices approve 1`. At most eight are active, because long rule files cost more and do not help.

The track record page shows how many tickets you accepted, and how many without asking for changes. That second number is the one to watch.

## Safety

- Agents work in `workspaces/`, on copies with invented data. The copy of a local app has no link back to the original.
- Their commands run in a sandbox (the built-in one on a Mac, bubblewrap and a firewall on Linux): writes only in that app's workspace, network only to its own test services. Installing packages can reach the internet, with install scripts off.
- App settings live outside the workspace, so agents cannot change their own commands, folders or ports.
- Agents never use git, GitHub or Jira. `team.py` does.
- Each ticket stops at $25 of usage at API prices.

## Design check

The control room is meant for a PM: it opens on what needs you, shows questions as choices, and keeps commands, code and test evidence one click away. The cost of a ticket is only at the end of its Activity tab. The palette comes from the Dose theme in [Hallmark](https://github.com/Nutlope/hallmark) (MIT); [Multica](https://github.com/multica-ai/multica) and [Plane](https://github.com/makeplane/plane) were looked at for layout, and none of their code is used. Earlier looks are in `panel/old-look` and `panel/station-look`.

Agents that change a page run `designcheck PATH`. It opens the page at desktop and narrow size and lists faults such as low contrast, using [Impeccable](https://github.com/pbakaus/impeccable)'s rules. It is free, runs on this Mac and uses no model.

## Tests

```bash
python3 tests/test_pipeline.py   # rules, flow, feedback loop, project setup and Jira, with no model calls
python3 tests/test_panel.py      # the control room: what it shows and what it refuses
python3 tests/test_sandbox.py    # run these one at a time, and this one never while a ticket is running: it uses the same database and ports
```

## Credits

The design check is Impeccable by Paul Bakaus (Apache-2.0).

Several ideas come from [pstack](https://github.com/cursor/plugins/tree/main/pstack) by Lauren Tan (MIT): turning repeated mistakes into checks before writing rules, filtering lessons by whether they will last, judging a test by whether it fails when behaviour breaks, and questioning the shared assumption after two failed fixes.

The control room's palette and layout rules come from the Dose theme in Hallmark (MIT). `vendor/frontend-design` is Apache-2.0; its license is beside it.

## What we measured

- **Proof scripts:** on a payments app, the before-and-after script caught 7 of 7 planted bugs, such as paying twice, and passed the correct version. One script, one app, bugs chosen by us.
- **Writing code:** on one monthly transfers ticket, the team and a single coding agent both passed 21 of 21 hidden checks. The team cost $4.23 and the single agent $0.90. One try each.

So the team does not write better code. It adds proof from someone other than the author.
