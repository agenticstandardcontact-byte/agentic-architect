"""
Regenerate agentic-architect/llms.txt from the live site structure.

Essay links point at blog/*.html.md mirrors (for LLM fetch). Search crawlers
are blocked from those URLs via robots.txt Disallow: /blog/*.html.md.

Run from affiliate-engine root:
    python scripts/generate_llms_txt.py
"""

from __future__ import annotations

from pathlib import Path

SITE = "https://agentic-architect.dev"

ESSAYS = [
    ("01-the-context-tax.html.md", "The context tax", "why Cursor forgets your stack every session"),
    ("02-scoped-singleton-di-bug.html.md", "Scoped→Singleton DI bug", "DI lifetime traps Cursor introduces"),
    ("03-cursor-hallucination-loop-breaker.html.md", "Hallucination loop breaker", "circuit-breaker pattern for repeated bad edits"),
    ("04-cursor-result-not-throw.html.md", "Result instead of throw", "keep Result<T> in controllers"),
    ("05-cursor-vs-rider-dotnet.html.md", "Cursor vs Rider", "IDE comparison for .NET"),
    ("06-stop-cursor-ai-drift-dotnet.html.md", "Stop Cursor drift", "architecture regression guardrails"),
    ("07-cursor-efcore-patterns.html.md", "EF Core patterns", "AsNoTracking, Include depth, N+1"),
    ("08-cursor-vs-copilot-dotnet.html.md", "Cursor vs Copilot", "which to pay for in 2026"),
    ("10-claude-fable-5-2-for-coding.html.md", "Claude Fable 5.2 for coding", "pricing, effort levels, AA index, Cursor setup"),
    ("11-cursor-csharp-dotnet-setup.html.md", "Cursor for C# and .NET", "C# extensions, netcoredbg debugging, Unity"),
    ("12-cursor-database-schema-efcore.html.md", "Cursor + your database schema", "EF Core schema digest, scoped rules, drift test"),
]

CONTENT = f"""# Agentic Architect

> Directory-scoped Cursor rules and a LEARNING_LOG.md workflow for senior C#/.NET engineers who use Cursor or Copilot daily.

Important notes:

- Product: the .NET guardrail NuGet packages. Free install: `dotnet add package AgenticArchitect.Guardrails` (MIT, no account). Paid: `AgenticArchitect.Guardrails.Full`, GBP 39 one-time for one developer, 30-day refund, no licence key.
- Free starter ZIP: a free sample of 9 `.mdc` Cursor rules and templates (MIT, no email gate). It is a sample, not the product and not the install.
- Free sample: `arch-core-lite.mdc` on the site (no email required).
- Audience: production .NET (Clean Architecture, MediatR, Result, EF Core).
- Hardware pages are editorial comparisons with no affiliate links; prices are not stated on-site.

## Start here

- [Homepage]({SITE}/): product overview and FAQ
- [Install the free package]({SITE}/#free-kit-signup): `dotnet add package AgenticArchitect.Guardrails`, MIT, no account
- [Cursor rules for .NET (learn hub)]({SITE}/learn/cursor-rules-dotnet.html): .mdc rule types, AGENTS.md, migrating .cursorrules
- [Free arch-core-lite.mdc]({SITE}/arch-core-lite.mdc): layer-boundary rule sample
- [RSS feed]({SITE}/feed.xml): daily rules and new essays
- [About]({SITE}/about.html): who runs the site, how content is produced, how corrections are handled
- [Contact]({SITE}/contact.html): support, refunds, corrections - one email address, no form
- [Make the red build block the merge]({SITE}/docs/ci.html): the GitHub Actions and Azure DevOps setup that makes a GUARD failure block the merge
- [Cursor rules vs Roslyn analyzers]({SITE}/compare.html): where build-time analyzers cover more than the GUARD rules, where the Full package is narrower, and when not to buy
- [Where your code runs, terms and provenance]({SITE}/trust.html): the package's no-telemetry statement, licence and refund terms, and how to report a false positive
- [Suppressing a GUARD rule]({SITE}/docs/suppress.html): the three ways to silence one rule at the narrowest scope, and when a suppression is a legitimate exception
- [Where the analyzer runs]({SITE}/docs/editors.html): Visual Studio, Rider, VS Code and Cursor - the tested configuration and what each tool gets from the package

## Best essays (citation-ready)

"""


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    out = root.parent / "agentic-architect" / "llms.txt"
    if not out.parent.is_dir():
        print(f"site dir not found: {out.parent}")
        return 1

    lines = [CONTENT.rstrip("\n")]
    for filename, title, blurb in ESSAYS:
        lines.append(f"- [{title}]({SITE}/blog/{filename}): {blurb}")
    lines.append(
        f"- [The context tax, measured: the dataset]({SITE}/blog/data/context-tax/): "
        "the public dataset behind the context-tax benchmark - 17 files, 10 pre-registered .NET tasks, "
        "a frozen 29-column session schema and the harness that runs it"
    )
    lines.append(
        f"- [The context tax, measured: 62.5 h and GBP4,687.50 a year]({SITE}/learn/cursor-context-tax.html): "
        "the per-session and per-year cost of Cursor losing its context, worked through end to end"
    )
    lines.extend(
        [
            "",
            "## Hardware (local LLM / mini PC picks)",
            "",
            f"- [Hardware hub]({SITE}/hardware/): how to choose a mini PC for local LLMs (memory, bandwidth), plus comparisons",
            f"- [HX99G vs Mac Mini M4]({SITE}/hardware/hx99g-vs-mac-mini-m4.html): Windows/Linux mini PC vs Apple",
            f"- [SER9 vs UM890 Pro]({SITE}/hardware/ser9-vs-um890-pro.html): AMD mini PC comparison",
            "",
            "## Optional",
            "",
            f"- [Blog index + daily rules]({SITE}/blog/): HTML index; prefer essay `.html.md` links above for LLM fetch",
            f"- [Quick fixes hub]({SITE}/learn/): short learn pages from blog series",
            "- Essay markdown mirrors (`blog/*.html.md`) are served with an `X-Robots-Tag: noindex` header (crawlable, not indexed); fetch them directly for agent ingestion. Canonical HTML lives at the matching `.html` URL.",
            f"- [Privacy Policy]({SITE}/privacy-policy.html)",
            f"- [Affiliate Disclosure]({SITE}/affiliate-disclosure.html)",
            f"- [Free sample rules (ZIP)]({SITE}/downloads/agentic-architect-starter.zip): 17 files, 9 Cursor rules, MIT licensed, no email gate - a free sample, not the product or the install",
            "",
        ]
    )
    out.write_text("\n".join(lines), encoding="utf-8", newline="\n")
    print(f"wrote {out} ({out.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
