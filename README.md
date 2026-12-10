<div align="center">

<img src="og-image.jpg" alt="Agentic Architect — Cursor rules and build-time guardrails for .NET" width="640" />

# 🏛️ Agentic Architect

### Cursor rules and build-time guardrails for senior C#/.NET engineers

[![Free starter — three rules, no card](https://img.shields.io/badge/Free_starter-3_rules-6ee7ff?style=for-the-badge&logo=github&logoColor=white)](https://agentic-architect.dev/#free-kit-signup)
[![License: MIT](https://img.shields.io/badge/License-MIT-4ade80?style=for-the-badge)](LICENSE.txt)

#### 🌐 **[agentic-architect.dev →](https://agentic-architect.dev/)**

</div>

---

## What this repository is

The source of [agentic-architect.dev](https://agentic-architect.dev/): a static site on Azure Static Web Apps, the essays, the free starter download in `downloads/`, and the CI checks that keep the pages honest.

## The free starter

Three Cursor rules and a learning-log template. Free, no card:

```
agentic-architect-starter/
├── rules/
│   ├── result-pattern.mdc     # business failures return Result, not exceptions
│   ├── di-scoping.mdc         # no Scoped service captured by a Singleton
│   └── ef-core-reads.mdc      # AsNoTracking and projection on read-only queries
├── LEARNING_LOG.md            # one-line ADRs the agent re-reads each session
└── QUICKSTART-FREE.md         # setup, about three minutes
```

- **[Download the starter zip](downloads/agentic-architect-starter.zip)** — five files, nothing else in the archive
- **[Free sample: `arch-core-lite.mdc`](arch-core-lite.mdc)** — a single boundary rule, no signup
- **[Setup guide](https://agentic-architect.dev/#free-kit-signup)** — the same three rules with the email signup

The exact file list of the zip is defined in one manifest and the build asserts against it, so the download and this page cannot drift apart. If a page or a listing names a rule file that is not in `downloads/agentic-architect-starter.zip`, that page is out of date.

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
