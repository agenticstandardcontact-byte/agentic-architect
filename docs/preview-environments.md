# Preview environments: the three-environment limit and how to clear it

Every pull request against `main` gets its own preview (pre-production) environment through `.github/workflows/azure-static-web-apps-ambitious-grass-09cd4cc10.yml`.

Azure's own name for these is a **staging environment**: the error message and the quota table below say staging where this page says preview, and the two words mean exactly the same thing.

The `agentic-architect` Static Web App is on the **Free** plan, and the Free plan allows **3 preview environments** at a time (Standard allows 10). The quota table is https://learn.microsoft.com/en-us/azure/static-web-apps/quotas.

## What the failure looks like

When all three slots are taken, `Build and Deploy Job` fails inside `Azure/static-web-apps-deploy@v1` with:

```
The content server has rejected the request with: BadRequest
Reason: This Static Web App already has the maximum number of staging environments
```

Run 49596948633 on PR #133 (`f1c581b8`) is the recorded example: the same head failed at 2026-12-15T17:01Z and again at 09:05Z, then passed on attempt 3 at 09:12Z with no code change. A red check there means capacity, not correctness, so read the log for the two lines above before you touch the branch.

## Why a slot stays taken

A preview's lifecycle is tied to its pull request, and the deletion is done by the `Close Pull Request Job` in that same workflow, which runs on `pull_request: closed`.

That workflow is currently `disabled_manually` (see `gh workflow list --all`). That is the state `gh` reports for a workflow somebody switched off by hand, and while it reads that way GitHub starts none of the workflow's jobs, so the close job never runs and a merged PR leaves its environment behind for ever.

## Clear the limit by hand

One line, from the repository root, with `az` (the Azure CLI, Microsoft's command-line tool for Azure) logged in to the **subscription** that owns the app. A subscription is the billing and access container the app's Azure resources are created in:

```powershell
python tools/swa_previews.py prune --apply
```

It lists every environment, reads the state of each preview's pull request, and deletes only the ones whose PR is `closed` or `merged`. It never touches `default` (production), and a preview whose PR state cannot be read is kept. Without `--apply` it prints the plan and deletes nothing.

`python tools/swa_previews.py status` is the read-only view; `python tools/swa_previews.py selftest` checks the verdict rules with no Azure call.

If the tool is unavailable, the underlying call is:

```powershell
az rest --method delete --url "https://management.azure.com/subscriptions/<sub>/resourceGroups/rg-agentic-architect/providers/Microsoft.Web/staticSites/agentic-architect/builds/<env-name>?api-version=2022-09-01"
```

In that URL `rg-agentic-architect` is the **resource group**, the folder Azure keeps related resources in (this one holds the Static Web App), `<sub>` is the subscription ID, and `api-version=2022-09-01` names the version of the Azure management REST API the call uses: each version pins the exact shape of the URL and the answer, and this command was written against that one. `<env-name>` is the name Azure gave the environment, which is not the pull-request number by rule: an environment is matched to its pull request by its source branch (measured 2026-12-17, environment `88` belongs to PR #132 while `138` happens to be PR #138), so read the name from `python tools/swa_previews.py status` instead of working it out from a PR number.

## Measured state, 2026-12-17

Before: three environments - `default` (production), `88` and `138`. An environment name is not a pull-request number by rule: `88` is the environment for PR #132, matched by its source branch, and it was stale because that pull request is closed; `138` was in use by an open pull request and was kept. Running `python tools/swa_previews.py prune --apply` deleted `88`, and `status` then reported `RESULT environments=2 stale=0`.

## Rendering a PR head without a preview

When the three slots are all held and a preview cannot deploy, render the PR head from a local checkout instead: `python tools/render_gate.py --site <checkout> --page <page> --label "PR #<n> head <sha>"` runs headless Chrome at 1280, 1024 and 375, checks header-nav geometry and writes PNGs plus `report.json` to `artifacts/render-gate/` (not committed); exit 0 is PASS.

## Still open

The bare `BadRequest` message is produced by the Azure deployment action, so making it name the cause and the fix means adding a step to the deploy workflow, which is deploy configuration and needs tech-lead approval before anyone edits it.

Re-enabling the workflow restores automatic reclamation at the close event, but it also re-enables every PR deploy, so that is the tech lead's call and not made here.
