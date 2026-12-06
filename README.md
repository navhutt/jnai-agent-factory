# JNAI Agent Factory

Independent engineering project by **Joshua Nava**, Microsoft Certified Power Platform Solution Architect Expert (PL-600).

[Professional portfolio](https://navhutt.github.io/) · [Enterprise reference implementation](https://github.com/navhutt/enterprise-copilot-studio)

## Problem

Building multiple Copilot Studio agents manually creates repetitive configuration work and makes deployments difficult to reproduce. This project explores a script-driven provisioning and verification approach.

## Architecture

```mermaid
flowchart LR
  A[Deployment configuration] --> B[PowerShell automation]
  B --> C[PAC CLI: agent configuration]
  B --> D[Dataverse Web API: schema and workflows]
  C --> E[Agent tool bindings]
  D --> E
  E --> F[Smoke checks]
```

## Implemented capabilities

- Provisioning and configuration of six Copilot Studio agents in a personal development sandbox.
- Four custom Dataverse business tables, synthetic fixtures and reusable cloud workflows.
- Workflow generation from native templates, agent-to-flow binding synchronization, and bulk instruction updates.
- Backup and preview before instruction changes; post-deployment verification.
- Structured query responses and confirmation-gated ticket mutations.

## Engineering evidence

| Metric | Development baseline |
| --- | --- |
| Published agents | 6 |
| Enabled cloud workflows | 10 |
| Infrastructure smoke checks | 19 passed, 0 failed, 1 optional skipped |

These are development-environment milestones, not production performance or customer outcomes.

## My role

Designed the architecture, implemented and iterated deployment scripts with AI-assisted development, configured the sandbox, resolved configuration and integration issues, and exercised the resulting workflows and agents.

## Public examples

[Configuration validation sample](examples/Test-AgentManifest.ps1) — a standalone illustrative script demonstrating fail-fast manifest validation. It does not deploy resources.

## Release boundaries

This public repository currently documents the implementation and provides illustrative code, rather than distributing the complete tested deployment framework. Original exports require sanitization before release. Real execution audit logging, multi-user authorization tests, concurrency-safe writes, runtime evaluations and portable deployment packaging remain further work.

No credentials, client records, live connection identifiers or tenant-specific exports are included.
