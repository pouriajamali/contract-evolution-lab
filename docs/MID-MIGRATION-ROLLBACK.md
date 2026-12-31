# Rehearse a rollback during backfill

The v0.1.0-preview.3 source release adds an opt-in drill on the existing gRPC and PostgreSQL path. It uses the same operation identity across legacy ticks and confirmed v2 milli-ticks, then repeats the four producer/consumer routes after a rollback. The database fixture, upstream checksums, Protobuf schemas and application dependency locks come from the existing lab.

## Build from a clean source copy

Use Ubuntu 24.04 x64 with a non-root user, Python 3.12 or newer and .NET SDK 10.0.404. The pinned PostgreSQL 18.6 fixture is extracted locally. Fetching the pinned public inputs and restoring NuGet packages requires network access on a fresh machine. With an existing verified fixture and package feed, build and run entirely offline.

```sh
export DOTNET_PROCESSOR_COUNT=2
dotnet restore ContractEvolution.slnx --locked-mode -m:1
python3 tools/build_apps.py --dotnet "$(command -v dotnet)" --rid linux-x64 --out artifacts/rollback-apps --commit v0.1.0-preview.3
python3 tools/fetch_services.py --out artifacts/upstream
python3 tools/prepare_linux.py --archives artifacts/upstream --out artifacts/services
python3 tools/integration.py --apps artifacts/rollback-apps --fixtures artifacts/services --out artifacts/rollback-run --mid-migration-rollback
python3 -m json.tool artifacts/rollback-run/rollback-receipt.json
```

An existing fixture must have the layout produced by `prepare_linux.py`. When building native Windows apphosts, use `win-x64`, the Windows path to `dotnet.exe`, and the existing Ubuntu-24.04 WSL prerequisites in the [README](../README.md). Use fresh output paths on each run. Exit code 0 with a `PASS` receipt indicates that SQL and gRPC checks passed and the owned fixture stopped. A nonzero exit indicates a failed or incomplete drill. Keep the run directory private because it contains fixture credentials and raw logs.

## Expected observations

| Checkpoint | Stage | Effects | Total ticks | What the drill verifies |
| --- | ---: | ---: | ---: | --- |
| Before rollback | 1 | 5 | 39 | Two seed rows are still pending. Concurrent 13-tick and 13,000-milli-tick requests for one ID return one `APPLIED` and one `REPLAY` with first receipt `39`. |
| After rollback and restart | 0 | 5 | 39 | The same five IDs, amounts, hashes and first receipts survive. The legacy consumer stays up while the upgraded consumer is stopped and then restarted. |
| After a fresh concurrent pair | 0 | 6 | 56 | Two compatible submissions of the same new 17-tick intent create one additional effect and return first receipt `56`. |

On both sides of rollback, each of the four routes replays 13 ticks and rejects 14 ticks with `CONFLICT` for the already committed ID. The legacy consumer denies the native v2 tuple. Consumer v2 replays that tuple with the original receipt. Independent SQL snapshots compare every row before and after those calls, including the canonical digest, normalized amount and first receipt. The JSON receipt records the routes, outcomes and final ledger.

## Upgrade and operating limits

Build the current source to use the drill. For the release download, keep the source ZIP and `SHA256SUMS.txt` together and run `sha256sum --check SHA256SUMS.txt` before extraction. GitHub shows signature verification for the release's source commit and annotated tag. The historical v0.1.0-preview.2 binary and source archives remain available from their own release with the verification procedure in [PROVENANCE.md](../PROVENANCE.md).

The no-flag regression scenario still exercises the full expand/backfill/contract lifecycle, including the existing stage-2 `ROLLBACK_BLOCKED` boundary. The two opt-in profiles serve different purposes and cannot be combined.

This is a bounded, single-host synthetic exercise. During this drill the rollback runs only after the upgraded writer stops. Stop the lab and preserve its history if an RPC reports `UNKNOWN`. The receipt is evidence for the observed requests and fixture, with no availability or production rollout guarantee.
