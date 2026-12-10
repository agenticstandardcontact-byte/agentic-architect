<div align="center">

<img src="og-image.jpg" alt="Agentic Architect — Cursor rules and build-time guardrails for .NET" width="640" />

# 🏛️ Agentic Architect

### Cursor rules and build-time guardrails for senior C#/.NET engineers

[![Free starter — nine rules, no card](https://img.shields.io/badge/Free_starter-9_rules-6ee7ff?style=for-the-badge&logo=github&logoColor=white)](https://agentic-architect.dev/#free-kit-signup)
[![License: MIT](https://img.shields.io/badge/License-MIT-4ade80?style=for-the-badge)](LICENSE.txt)

#### 🌐 **[agentic-architect.dev →](https://agentic-architect.dev/)**

</div>

---

## What this repository is

The source of [agentic-architect.dev](https://agentic-architect.dev/): a static site on Azure Static Web Apps, the essays, the free starter download in `downloads/`, and the CI checks that keep the pages honest.

## The free starter

Nine Cursor rules, a learning-log template, an ADR template with three worked examples, and the hydrate prompt. Free, no card:

```
agentic-architect-starter/
├── .cursor/rules/             # nine directory-scoped .mdc rules
│   ├── api-conventions.mdc
│   ├── arch-core.mdc
│   ├── bug-breaker.mdc
│   ├── di-scoping.mdc
│   ├── dotnet-di.mdc
│   ├── ef-core-reads.mdc
│   ├── persistence.mdc
│   ├── result-pattern.mdc
│   └── xunit-conventions.mdc
├── LEARNING_LOG.md            # one-line ADRs the agent re-reads each session
├── QUICKSTART.md              # setup, about three minutes
├── prompts/hydrate-learning-log.md
├── templates/                 # LEARNING_LOG.md, ADR-template.md, 3 worked ADR examples
└── LICENSE                    # MIT
```

- **[Download the starter zip](https://agentic-architect.dev/downloads/agentic-architect-starter.zip)** — 17 files, nothing else in the archive
- **[Free sample: `arch-core-lite.mdc`](arch-core-lite.mdc)** — a single boundary rule, no signup
- **[Setup guide](https://agentic-architect.dev/#free-kit-signup)** — the same nine rules

The zip is a checked-in file in this repository, `downloads/agentic-architect-starter.zip`: 18,090 bytes, sha256 `ed32023331fe8fa2e71ffff9be0dc29cdd102d5f0ff99249222b3be96d75c2da`. Its nine `.mdc` rules are byte-identical to `kit/.cursor/rules/` in the engine repository at commit `44e9c27b`. The engine does not regenerate it yet — affiliate-engine#112 makes the build reproduce this exact archive, and until it merges this download is a checked-in artefact, not a build output. If a page or a listing names a rule file that is not in that archive, that page is out of date.

## What we are building next

Rules are advice: an agent reads them, agrees, and can still ship the same defect an hour later. What holds a boundary is a test that fails.

**Agentic Architect Guardrails** is a .NET suite that makes `dotnet test` fail when an agent breaks an architectural rule, and prints the failure in a form the agent can read and fix itself. It is in development and not on sale; the site will say when it is, and nothing here is a promise of a date.

## Licence

MIT for this repository and the free rule files — see [LICENSE](LICENSE.txt). Guardrails is a separate product with its own terms.

## Support

- **Email:** [agenticstandardcontact@gmail.com](mailto:agenticstandardcontact@gmail.com)
- **GitHub Issues:** [open one →](https://github.com/agenticstandardcontact-byte/agentic-architect/issues)
- **Website:** [agentic-architect.dev](https://agentic-architect.dev/)

---

<div align="center">

### Rules are the map. The build is the fence.

**[Start with the free rules →](https://agentic-architect.dev/#free-kit-signup)**

</div>
