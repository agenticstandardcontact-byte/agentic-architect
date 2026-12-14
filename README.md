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

Nine Cursor rules, a learning-log template, an ADR template with three worked examples, the hydrate prompt and the QUICKSTART, under the MIT licence. Free, no card:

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
├── QUICKSTART.md              # setup, about three minutes
├── prompts/hydrate-learning-log.md
├── templates/                 # LEARNING_LOG.md, ADR-template.md, 3 worked ADR examples
└── LICENSE                    # MIT
```

- **[Download the starter zip](https://agentic-architect.dev/downloads/agentic-architect-starter.zip)** — 17 files, nothing else in the archive
- **[Free sample: `arch-core-lite.mdc`](arch-core-lite.mdc)** — a single boundary rule, no signup
- **[Setup guide](https://agentic-architect.dev/#free-kit-signup)** — the same nine rules

The exact file list of the zip is defined in one manifest, and the build reproduces the shipped archive: 18,090 B, sha256 `ed32023331fe…`. Two builds from the engine repository at `1c2960a7` produced it byte for byte, so the download and this page cannot drift apart. If a page or a listing names a rule file that is not in `downloads/agentic-architect-starter.zip`, that page is out of date.

### Tiers

| Tier | Who it is for | Status |
|---|---|---|
| **Free** | the archive above; personal and commercial use; no support and no update promise | download now |
| **Solo** | one developer, one product; the paid guardrail rules and the pinned config set; 12 months of updates | not on sale yet |
| **Team** | up to 10 developers, unlimited internal products; otherwise identical to Solo | not on sale yet |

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
