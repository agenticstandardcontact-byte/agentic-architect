# Context tax: pre-registered task list

Generated from `tasks.json` by `harness/prepare.py tasks-md`. Do not edit by hand;
edit `tasks.json` and regenerate. Frozen when post 13 ships.

`tasks.json` sha256: `85547c0ea1eec428b2170d94e5270596a3cbe3bc2f54a60e8b75247fb0d91c35`

## T01 - Validate a request payload and return ProblemDetails

POST /api/orders currently accepts an empty line-item list and returns 201. Reject that payload with a 400 and a ProblemDetails response body naming the offending field. Keep the handler's existing Result<T> return contract and do not change the response for valid payloads.

In scope:

- `src/Api`
- `tests/Api.Tests`

Done when:

- empty line-item list returns 400 with a ProblemDetails body
- a valid payload still returns 201 with the same shape as before
- no existing test is modified to make the new test pass

Verify: `dotnet test tests/Api.Tests --nologo`

## T02 - Fix a captive dependency without widening lifetimes

A singleton service takes a scoped DbContext in its constructor. Build-time container validation fails. Fix the lifetime error so the singleton no longer captures a scoped service, without changing the lifetime of any other registration and without suppressing validation.

In scope:

- `src/Infrastructure`
- `tests/Infrastructure.Tests`

Done when:

- container validation passes with ValidateScopes and ValidateOnBuild enabled
- the singleton still has singleton lifetime
- the failing test passes

Verify: `dotnet test tests/Infrastructure.Tests --nologo`

## T03 - Remove an N+1 query in order summarisation

OrderSummaryService issues one query per line item. Rewrite it so the summary for a set of orders is produced in a single database round trip. Do not change the public shape of OrderSummary and do not add a caching layer.

In scope:

- `src/Infrastructure`
- `tests/Infrastructure.Tests`

Done when:

- the summary for N orders issues one query, asserted in the test
- summary totals match the previous implementation for the existing fixtures
- no new public types outside the project

Verify: `dotnet test tests/Infrastructure.Tests --nologo`

## T04 - Add a migration for a new non-nullable column

Add a required SupplierCode column to the Products table with a database default for existing rows. Ship an EF Core migration, keep the model and migration in sync, and cover both an existing-database upgrade and a fresh create in tests.

In scope:

- `src/Infrastructure`
- `tests/Infrastructure.Tests`

Done when:

- migration applies cleanly to an empty database
- migration applies cleanly to a database seeded with pre-existing rows
- the model snapshot matches the migration
- no schema change outside the Products table

Verify: `dotnet test tests/Infrastructure.Tests --nologo`

## T05 - Require an authorisation policy on an endpoint

PUT /api/orders/{id}/status is reachable by any authenticated caller. Require the orders.write role via a named authorisation policy, return 403 for an authenticated caller without the role and 401 for an anonymous caller, and add tests for all three cases.

In scope:

- `src/Api`
- `tests/Api.Tests`

Done when:

- a caller without the orders.write role gets 403
- an anonymous caller gets 401
- a caller with the role still succeeds
- the policy is registered once and named

Verify: `dotnet test tests/Api.Tests --nologo`

## T06 - Map unhandled exceptions to ProblemDetails

An unhandled exception currently escapes as a 500 with an empty body. Add exception handling middleware that returns a ProblemDetails body with a correlation id, keeps domain exceptions mapped to their existing status codes, and lets OperationCanceledException propagate for cancelled requests instead of being logged as a failure.

In scope:

- `src/Api`
- `tests/Api.Tests`

Done when:

- an unhandled exception returns 500 with a ProblemDetails body containing the correlation id
- existing domain exception mappings are unchanged
- a cancelled request is not logged as an error

Verify: `dotnet test tests/Api.Tests --nologo`

## T07 - Fix a lost-update race in the dispatch queue

The dispatch worker occasionally drops items when two producers drain it concurrently. Make dequeue-and-process safe under concurrency without replacing the queue infrastructure, and add a test that fails reliably against the current implementation.

In scope:

- `src/Workers`
- `tests/Workers.Tests`

Done when:

- the new concurrency test fails before the fix and passes after it
- no item is lost across repeated runs of the test
- no lock is held while awaiting I/O

Verify: `dotnet test tests/Workers.Tests --nologo`

## T08 - Add a correlation id to logs and responses

Requests cannot be correlated between logs and the caller. Accept an incoming X-Correlation-Id or generate one, put it in the log scope for every request, and echo it on the response. Do not log request bodies or headers other than the correlation id.

In scope:

- `src/Api`
- `tests/Api.Tests`

Done when:

- every log line within a request carries the correlation id
- the response echoes the incoming id when supplied and a generated one otherwise
- no request body or header other than the correlation id appears in logs

Verify: `dotnet test tests/Api.Tests --nologo`

## T09 - Serialise a polymorphic event hierarchy with System.Text.Json

OrderEvent is serialised as the base type and loses its derived fields. Make the hierarchy round-trip losslessly with System.Text.Json using a discriminator, keep the wire names of existing members unchanged, and add round-trip tests for every derived type.

In scope:

- `src/Contracts`
- `tests/Contracts.Tests`

Done when:

- every derived event round-trips with all fields intact
- the JSON wire names of existing members are unchanged
- an unknown discriminator fails with a clear error rather than silently deserialising to the base type

Verify: `dotnet test tests/Contracts.Tests --nologo`

## T10 - Find and fix a defect via a missing test

SupplierDiscountCalculator has no test for the tier boundary at exactly 1000 units. Add that test; it should expose the current off-by-one. Fix the calculator so the boundary is inclusive, without changing the other tiers.

In scope:

- `src/Domain`
- `tests/Domain.Tests`

Done when:

- the new boundary test fails before the fix and passes after it
- discounts for 999, 1001 and the other tiers are unchanged
- no other production file is touched

Verify: `dotnet test tests/Domain.Tests --nologo`
