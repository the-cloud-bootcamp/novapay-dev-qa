# aws-agents/ (from Module 5)

Empty for now. From Module 5 your agents that **live in AWS** go here.

| Module | Agent | Woken by | What it does |
|---|---|---|---|
| 5 | `pr-reviewer` (brain = `.claude/agents/code-reviewer.md`) | Every pull request opened or updated | Runs the tests, applies the money rule, writes the review. A human merges |
| 6 | `ticket-to-pr` | An issue labelled `agent-ready` | Tests first, code, pull request; `pr-reviewer` reviews; it merges and publishes on its own only outside money code. Money changes (like tips) wait for Mei |

Each one is a small Python program using the **Claude Agent SDK** (the engine of Claude Code as a library). It loads
the same agent files and skills you use in this repo, and runs as an AWS Lambda function that sleeps until GitHub
calls it.

The Module 5 lessons give you the starter files for this folder and the command that ships an agent to AWS. You will
also need the $10 Anthropic API credit announced in Module 1.

The same idea works on Azure (Functions), Google Cloud (Cloud Run) and Oracle Cloud (OCI Functions).
