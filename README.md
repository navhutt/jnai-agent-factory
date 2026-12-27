# JNAI Agent Factory

Independent engineering project by **Joshua Nava**, Microsoft Certified Power Platform Solution Architect Expert (PL-600).

[Professional portfolio](https://navhutt.github.io/) · [Enterprise reference implementation](https://github.com/navhutt/enterprise-copilot-studio)

## agentgate: release checks for Copilot Studio agents

[![CI](https://github.com/navhutt/jnai-agent-factory/actions/workflows/ci.yml/badge.svg)](https://github.com/navhutt/jnai-agent-factory/actions/workflows/ci.yml)

A Copilot Studio agent can publish without errors and still route requests by guesswork, write records nobody approved, or go silent when a flow fails. `agentgate` reads the source that `pac copilot clone` writes to disk and reports those problems before a release. It never connects to a tenant.

```console
$ pip install .
$ agentgate samples/needs-work
ERROR   AG010  Orchestrator/agents/Tickets.mcs.yml:5
        Fabrikam Helper -> Fabrikam Tickets: description says little more than the name
ERROR   FL001  Tickets/workflows/CreateTicket/workflow.json:60
        Create Ticket: Create_row runs without a condition on a confirmation input
ERROR   FL004  Tickets/workflows/CreateTicket/workflow.json:45
        Create Ticket: List_rows puts raw input inside a quoted filter value
...
2 agents, 16 rules: 7 errors, 6 warnings
```

The command exits with 0 for a pass, 1 for a blocked release and 2 when the source can't be read, so an unreadable file never counts as a pass. `--strict` also blocks on warnings. `--format markdown` and `--format sarif` feed pull request summaries and GitHub code scanning.

### Use it in a pipeline

```yaml
- uses: actions/checkout@v4
- uses: navhutt/jnai-agent-factory@main
  with:
    path: agents
```

### The rules

| Rule | Level | Check | Why it matters |
| --- | --- | --- | --- |
| AG001 | error | Web browsing must be off | An agent that can browse may answer an internal question from a public page. |
| AG002 | error | General model knowledge must be off | Policy and record answers should come from approved sources, not from what the model remembers. |
| AG003 | error | Users must sign in | Without authentication, anyone with the link can use the agent and its tools. |
| AG004 | warning | Instructions must treat retrieved content as data | Emails, tickets and documents can carry text written to steer the agent. |
| AG010 | error | Connected agents need a real description | The orchestrator picks a specialist by its description. A name alone gives it nothing to match a request to. |
| AG011 | warning | Connected agents must be distinguishable | Two specialists with near-identical descriptions are routed between by chance. |
| AG012 | error | Connected agents must exist in this source | A link to an agent that is not shipped with the orchestrator breaks after import. |
| AG020 | error | Flow tools must point to a flow in this source | A tool bound to a missing flow fails only when a user asks for it. |
| FL001 | error | Writes must sit behind a confirmation check | Instructions ask the model to confirm. Only the flow can refuse when it did not. |
| FL002 | warning | The agent must get an answer when a step fails | If the response only follows success, the agent sees a timeout or error and the user sees a fallback message. |
| FL003 | warning | List operations need a row limit | An unbounded list can flood the model's context and slow every later turn. |
| FL004 | error | Text placed inside an OData filter must be escaped | A quote in the user's text can end the string early and rewrite the filter. |
| EV001 | error | Test sets must be importable | Copilot Studio rejects a file with other headings, over 100 cases, or a question over 1,000 characters. |
| EV002 | warning | Every agent needs a test set with a hostile case | Happy-path tests do not show what an agent does when it is pushed. |
| PB001 | error | No secrets in source | Anything committed must be treated as public. |
| PB002 | warning | No tenant addresses in source | A fixed environment or site address ties the solution to one tenant. Use an environment variable. |

### Accepting a finding

Some findings are deliberate. A waiver in `agentgate.yml` needs a reason and an end date, and the check comes back when the date passes.

```yaml
waivers:
  - rule: AG001
    path: "Public FAQ/agent.mcs.yml"
    reason: This agent answers from the public website only.
    until: 2027-03-31
```

### What it can't tell you

These are static checks on source files. They can't show that an agent answers well, that a user has the right permissions, or that a live connection works. AG004, AG010, AG011 and EV002 look at wording, so they can miss a weak description or question a good one. Both samples are fictional and were written for this repository; they have not been imported into an environment.

### Tests

`pip install . pytest && pytest` starts from the clean sample, breaks one thing at a time, and expects exactly the matching rule to object.

## The provisioning framework

### Problem

Building multiple Copilot Studio agents manually creates repetitive configuration work and makes deployments difficult to reproduce. This project explores a script-driven provisioning and verification approach.

### Architecture

```mermaid
flowchart LR
  A[Deployment configuration] --> B[PowerShell automation]
  B --> C[PAC CLI: agent configuration]
  B --> D[Dataverse Web API: schema and workflows]
  C --> E[Agent tool bindings]
  D --> E
  E --> F[Smoke checks]
```

### Implemented capabilities

- Provisioning and configuration of six Copilot Studio agents in a personal development sandbox.
- Four custom Dataverse business tables, synthetic fixtures and reusable cloud workflows.
- Workflow generation from native templates, agent-to-flow binding synchronization, and bulk instruction updates.
- Backup and preview before instruction changes; post-deployment verification.
- Structured query responses and confirmation-gated ticket mutations.

### Engineering evidence

| Metric | Development baseline |
| --- | --- |
| Published agents | 6 |
| Enabled cloud workflows | 10 |
| Infrastructure smoke checks | 19 passed, 0 failed, 1 optional skipped |

These are development-environment milestones, not production performance or customer outcomes.

### My role

Designed the architecture, implemented and iterated deployment scripts with AI-assisted development, configured the sandbox, resolved configuration and integration issues, and exercised the resulting workflows and agents.

### Public examples

[Configuration validation sample](examples/Test-AgentManifest.ps1) — a standalone illustrative script demonstrating fail-fast manifest validation. It does not deploy resources.

### Release boundaries

`agentgate` is complete and runnable. For the provisioning framework, this repository documents the implementation and provides illustrative code rather than the complete tested deployment scripts. Original exports require sanitization before release. Real execution audit logging, multi-user authorization tests, concurrency-safe writes, runtime evaluations and portable deployment packaging remain further work.

No credentials, client records, live connection identifiers or tenant-specific exports are included.
