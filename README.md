# NovaPay · Dev & QA

**AI Agents Bootcamp · Track 3 · The Cloud Bootcamp**

> NovaPay is a fictional fintech created for this bootcamp. The AWS account, the app and the work are real.

## Your story

Imagine your first days working in the **Dev & QA team** at NovaPay, a payments company in Austin, Texas, for small
businesses like **Bean & Bloom Coffee**. You join as a senior member of the team. This repo holds the **real NovaPay
code**: the Python API function, the web pages and the tests.

Your first ticket is worth one cent. Bean & Bloom wrote in:

> "$10.59 on the receipt, $10.58 in my dashboard."

Your manager is **Mei Chen, Engineering Manager, Payments**. Her rule, and the first thing your agents learn:

> "Money is never a float."

You will not do this work alone. This repo comes with a **team of AI agents**, each one a file in `.claude/agents/`.
You give them the job, they do the work in front of you, and you make the calls.

## The six modules

| Module | NovaPay asks | Your agents do | What you SEE |
|---|---|---|---|
| **1 · The one-cent bug** | Bean & Bloom: "$10.59 on the receipt, $10.58 in my dashboard." | `qa-engineer` writes a test that fails on the bug; `backend-developer` fixes it; you publish the new version with `novapay deploy` | The app running in HQ Preview; the test red, then green; buy again on your phone: $10.59 everywhere |
| **2 · Partial refunds** | Alex's ticket: refund part of a payment | Tests first, including "refund twice"; a refund is saved only once even after a double click; a pull request | Refund $3 of $10.59; a double click refunds once |
| **3 · Pay hidden on phones** | Bean & Bloom: "Customers can't find Pay." | Your agent drives a real browser through MCP, takes a phone-size screenshot, writes a failing test, fixes it | The screenshot with the banner covering Pay; then fixed |
| **4 · Upgrade as a team** | Mei: "Old libraries, 45% tested." | A coordinator with `upgrade-engineer`, `qa-engineer` and `code-reviewer`; hooks run the tests before every commit | Test coverage going up; version 2.0 |
| **5 · The PR reviewer** | Mei: "Review every pull request." | An agent in AWS (`pr-reviewer`, brain = `code-reviewer.md`) wakes up on every pull request and reviews it | Its review quoting the one-cent test on a teammate's change |
| **6 · Ticket to shipped change** | Alex: "A tip option." | An agent in AWS turns a labelled ticket into a shipped change on its own, except money code, which waits for Mei | A ticket shipped with nobody typing code; "Add a tip" after Mei's merge |

### Portfolio lines

| Module | Portfolio line |
|---|---|
| 1 | NovaPay: Finding and Fixing a Payment Rounding Bug in a Serverless API with AI Agents using Claude Code |
| 2 | NovaPay: Test-First Partial Refunds, Safe against Double Clicks, with AI Agents using Claude Code |
| 3 | NovaPay: Reproducing and Fixing a Mobile Checkout Bug in a Real Browser with AI Agents using Claude Code and MCP |
| 4 | NovaPay: Upgrading an App and Raising Test Coverage with a Team of AI Agents using Claude Code |
| 5 | NovaPay: An Event-Driven AI Pull-Request Reviewer on AWS that Enforces Money Rules, Built with AI Agents using Claude Code and the Claude Agent SDK |
| 6 | NovaPay: From a Labelled Ticket to a Shipped Feature by an Autonomous AI Agent on AWS with a Playbook, Built with AI Agents using Claude Code |

## What is in this repo

| Path | What it is |
|---|---|
| `POLICY.md` | NovaPay's rules for AI agents. Every agent reads it first |
| `app/` | The NovaPay app: the API function, the pages and the tests (see `app/README.md`) |
| `.claude/agents/` | Your team: `backend-developer`, `qa-engineer`, `code-reviewer`, `upgrade-engineer` (Module 4) |
| `.claude/skills/` | Saved recipes: `novapay-cli` (the helper command), `money-test` (how to test money the safe way) |
| `.claude/settings.json` + `.claude/hooks/guard.py` | The guard: blocks the few commands an agent must never run |
| `aws-agents/` | Your agents that live in AWS, from Module 5 |
| `CLAUDE.md` | **Not here yet.** Your agent writes it in Module 1: it is the agent's memory of this project |

## Before you start (once, in the Module 1 lessons)

1. **Launch Stack.** Click the Launch Stack button in the lesson. It creates NovaPay in your AWS account (stack name
   `novapay`, region `us-east-1`), the agent's own user `novapay-agent` with its limited permissions, and a **$50
   budget with a hard stop**.
2. **Copy the agent's key.** In the stack's **Outputs** tab, open the link to the secret `novapay-agent-key` in
   Secrets Manager and click **Retrieve secret value**.
3. **Put it in HQ.** In AI Workforce One HQ, open **Team Secrets** and add `AWS_ACCESS_KEY_ID` and
   `AWS_SECRET_ACCESS_KEY` (as secrets) and `AWS_DEFAULT_REGION` = `us-east-1` (as a variable).
4. **Restart the HQ session.** Secrets only reach the session when it starts.
5. **Install the helper.** In the session: `curl -fsSL https://novapayus.com/install.sh | bash`, then
   `novapay status` to see NovaPay's address.

## How to start

1. On GitHub, click **Use this template** → create your own copy of `novapay-dev-qa`.
2. Create a GitHub token limited to that one repo and add it to HQ Team Secrets as `GH_TOKEN`. Restart the session.
3. In your HQ session, ask the agent to clone your repo into your home folder (`~/novapay-dev-qa`).
4. **Connect your repo's agents to HQ** (once): ask the agent to run `bash ~/novapay-dev-qa/setup.sh`, then click **Restart**
   on the session. Why: HQ starts Claude Code in your home folder, and Claude Code reads agents, skills and the guard
   from the folder it starts in or from `~/.claude`. The script links this repo's `.claude/agents`, `.claude/skills` and
   the guard hook into `~/.claude`, and installs the GitHub CLI (`gh`) if it is missing. After the restart, `/agents`
   lists your team.
5. Open `.claude/agents/` together and read `qa-engineer.md` and `backend-developer.md`: these are the job
   descriptions your agents read every time.
6. Make your first request (type it, or dictate it with Wispr Flow):

> Use the backend-developer agent. Read POLICY.md and app/README.md, then write a CLAUDE.md for this repo that
> explains how to run, test and deploy the app, and the money rule. Plan first and wait for my OK.

## The Module 1 project: "The one-cent bug"

1. **Your repo, your agents, the agent's memory.** Clone the repo, read the agent files, let the agent write
   `CLAUDE.md` (how to run, how to test, how to deploy, the money rule).
2. **Run the app in HQ.** From the repo folder, `cd ~/novapay-dev-qa && novapay dev` starts a local copy of NovaPay
   with an in-memory database on port 3000 (it starts empty every time; HQ itself uses 8080, so if 3000 is busy it
   takes the next free port and says which, or choose one with `novapay dev --port 5173`). Open it in HQ Preview. Run the tests:
   `python3 -m pytest app/tests` (5 tests, all green). If it says "No module named pytest", the agent installs it
   once with `pip install --user pytest` (or `uv pip install pytest`).
3. **Reproduce the bug in HQ Preview.** In the local copy, buy an Oat Milk Latte ($4.85), a Blueberry Muffin ($3.55)
   and a Chocolate Chip Cookie ($2.19) with the test card `4242 4242 4242 4242`. Look at the receipt ($10.59), then
   at the dashboard ($10.58). Nothing in AWS is touched while you explore.
4. **A test that fails.** Ask `qa-engineer` to write a test with that exact cart that expects 1059 cents. Watch it
   fail (red). That failing test is the bug, proven.
5. **Find and fix.** Ask `backend-developer` to find where the total is computed, explain in plain words why a cent
   disappears, and fix it so money is whole cents from the start. Plan first, then OK.
6. **Green.** Run all the tests again. Everything passes.
7. **Ship it.** After your OK, `novapay deploy` (from the repo folder) publishes the new API version and pages. Open
   the live app (the address from `novapay status`) and buy the same cart on your phone: the receipt and the
   dashboard both say $10.59.
8. **Save your work.** The agent commits on a branch and opens a pull request, explaining each Git step.

**Done means:** the one-cent test is in the repo and passes, the fix is live, the receipt and the dashboard agree,
and the pull request explains the bug in plain words.

**Looking ahead:** this test now protects every future change. In Module 5 your reviewer agent quotes it on a
teammate's pull request.

## If you get stuck

- Press **Esc** to stop the agent at any time (stuck, slow, wrong direction). Then ask again or correct it.
- To start fresh, create a **new session in HQ**. Your repo and files are still there.

#GoForIT
