# Contract Evolution & Safe Rollout Lab

Maintained by [Pouria Jamali](https://github.com/pouriajamali) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md)

<!-- reviewer-entry:begin -->
## Start with the implementation

The application executables and acceptance policy are C#. Python coordinates the independent rollout and failure scenarios. A Protobuf parse is deliberately separate from permission to act.

[Policy.cs](src/Core/Policy.cs) → [Consumer.cs](src/Shared/Consumer.cs) → [PolicyTests.cs](tests/Core.Tests/PolicyTests.cs)

[Preview releases](https://github.com/pouriajamali/contract-evolution-lab/releases)

The existing setup, validation results and release boundaries continue below.
<!-- reviewer-entry:end -->

Four versioned gRPC programs let engineers rehearse a database migration with live old and new clients. Explicit semantic versions, capabilities and units determine which requests can take effect. A durable operation ID lets callers retry after a lost acknowledgement without creating a second effect.

## Quickstart — rehearse a partial-backfill rollback

The [v0.1.0-preview.3 source release](https://github.com/pouriajamali/contract-evolution-lab/releases/tag/v0.1.0-preview.3) adds the rollback drill and a JSON receipt. The [upgrade guide](docs/MID-MIGRATION-ROLLBACK.md) includes a clean build, prerequisites, expected output and troubleshooting. The Windows and Linux binary downloads belong to the [v0.1.0-preview.2 historical release](https://github.com/pouriajamali/contract-evolution-lab/releases/tag/v0.1.0-preview.2).

From the checked-out source root, with the four local app builds and the prepared fixture in place, run:

```sh
python3 tools/integration.py --apps artifacts/rollback-apps --fixtures artifacts/services --out artifacts/rollback-run --mid-migration-rollback
```

The drill exercises all four producer-to-consumer routes on both sides of rollback. Expect `ROLLBACK_COMMITTED`, a return from stage 1 to stage 0, and a final ledger of six synthetic effects totaling 56 ticks. The drill uses a fresh single-host loopback database. Its results apply to this fixture and these requests.

```mermaid
flowchart LR
    P[Producers v1 and v2] --> C[Consumers v1 and v2]
    C --> E[Stage 1: two seed rows still pending]
    E --> S[Stop consumer v2]
    S --> R[Rollback to stage 0]
    R --> V[Restart consumer v2 and replay all four routes]
    V --> O[Compare IDs, ticks and first receipts with independent SQL]
```

## Start with the counterexamples

| Decision | Executable evidence |
| --- | --- |
| Add a field without breaking old binaries | Actual v1/v2 producers by v1/v2 gRPC consumers: all four combinations |
| Change an existing wire type | Pinned Buf FILE check rejects the negative fixture |
| Reinterpret amount units | Old consumer denies new version/capability/unit; new consumer requires explicit confirmation |
| Convert through old ProtoJSON | Binary roundtrip retains an unknown confirmation; JSON roundtrip loses it and the action is denied |
| Lose an acknowledgement after commit | Kill the owned consumer, then resolve using the same identity and normalized intent |
| Remove the legacy database column | Old binary returns SCHEMA_UNSUPPORTED; rollback is explicitly blocked |
| Keep an old writer independent of the new column | Test-only pre-fill database guard observes null scaled input from v1 and the unchanged original trigger supplies the stored scaled value; app/core/contract hashes stay fixed across stages |

## Run the historical binary preview

Preview version: [`v0.1.0-preview.2`](https://github.com/pouriajamali/contract-evolution-lab/releases/tag/v0.1.0-preview.2). Download **[Windows x64](https://github.com/pouriajamali/contract-evolution-lab/releases/download/v0.1.0-preview.2/contract-evolution-lab-v0.1.0-preview.2-win-x64.zip)**, **[Linux x64](https://github.com/pouriajamali/contract-evolution-lab/releases/download/v0.1.0-preview.2/contract-evolution-lab-v0.1.0-preview.2-linux-x64.tar.gz)** or [source](https://github.com/pouriajamali/contract-evolution-lab/releases/download/v0.1.0-preview.2/contract-evolution-lab-v0.1.0-preview.2-source.zip). Get the [checksums](https://github.com/pouriajamali/contract-evolution-lab/releases/download/v0.1.0-preview.2/SHA256SUMS.txt), [checksum signature](https://github.com/pouriajamali/contract-evolution-lab/releases/download/v0.1.0-preview.2/SHA256SUMS.txt.sig) and [public key](https://github.com/pouriajamali/contract-evolution-lab/releases/download/v0.1.0-preview.2/SIGNING-PUBLIC-KEY.pub); verify downloaded bytes with [PROVENANCE.md](PROVENANCE.md) before executing them. Local builds and CI artifacts are separate from published releases.

The prepared Windows/Linux self-contained package has `apps/producer-v1`, `apps/producer-v2`, `apps/consumer-v1`, `apps/consumer-v2`, tools, descriptors, licenses and a source manifest. Each executable has offline `--help` and `--version`; no SDK is required to run it.

From the package root on Windows PowerShell:

```powershell
.\apps\producer-v1\producer-v1.exe --help
python tools/fetch_services.py --out artifacts/upstream
if ($LASTEXITCODE -ne 0) { throw 'Fixture fetch failed' }
$linuxHere = (wsl -d Ubuntu-24.04 -- wslpath -a (Get-Location).Path).Trim()
if ($LASTEXITCODE -ne 0) { throw 'Existing Ubuntu WSL required' }
wsl -d Ubuntu-24.04 -- python3 "$linuxHere/tools/prepare_linux.py" --archives "$linuxHere/artifacts/upstream" --out "$linuxHere/artifacts/services"
if ($LASTEXITCODE -ne 0) { throw 'Fixture preparation failed' }
python tools/integration.py --apps apps --fixtures artifacts/services --out artifacts/demo
if ($LASTEXITCODE -ne 0) { throw 'Demo failed; retain evidence' }
Get-Content artifacts/demo/receipt.json
```

Native Linux, from the package root:

```sh
python3 tools/fetch_services.py --out artifacts/upstream &&
python3 tools/prepare_linux.py --archives artifacts/upstream --out artifacts/services &&
python3 tools/integration.py --apps apps --fixtures artifacts/services --out artifacts/demo &&
cat artifacts/demo/receipt.json
```

Prerequisites: Python 3.12+, existing Ubuntu 24.04 x64 (Windows uses an existing Ubuntu-24.04 WSL distribution), OpenSSH for provenance verification, and internet for five pinned PostgreSQL/support archives. They are extracted into your chosen directory, never installed as system services. No Docker, account, paid cloud or Buf registry is required. Use new output paths: existing candidate/demo evidence is not overwritten. The profile sets `DOTNET_PROCESSOR_COUNT=2` only for its children; it changes no host CPU, timer, security or power settings.

Do not upload the demo directory: `connection.private.json` contains a generated temporary lab-only password. The supervisor owns its fresh PostgreSQL cluster and stops it at the end; scratch/logs remain private for inspection.

## Source and static contract checks

Build and run source unit tests with exact SDK 10.0.404 / unit runtime 10.0.15 / C# 14 (install both in the same SDK root):

```sh
dotnet restore tests/Core.Tests/Core.Tests.csproj --locked-mode -p:RuntimeFrameworkVersion=10.0.15 -p:EnableRuntimePackDownload=false
dotnet build tests/Core.Tests/Core.Tests.csproj -c Release --no-restore -m:1 -p:RuntimeFrameworkVersion=10.0.15 -p:EnableRuntimePackDownload=false -p:RollForward=Disable -p:UseSharedCompilation=false
python -c "from pathlib import Path; Path('artifacts').mkdir(exist_ok=True)"
dotnet exec --fx-version 10.0.15 --roll-forward Disable tests/Core.Tests/bin/Release/net10.0/Core.Tests.dll -noLogo -result-xml artifacts/unit.xml
python tools/fetch_buf.py --out artifacts/buf
# Windows binary: artifacts/buf/buf-Windows-x86_64.exe
python tools/check_contracts.py --buf artifacts/buf/buf-Linux-x86_64 --out artifacts/contracts
```

The unit-only override does not change the four runtime10.0.14 app targets or published preview.2. Those packages and PG18.6 are frozen reproduction inputs; they are not current-patch production recommendations. This source-tool change retains the existing stable Npgsql/gRPC/Protobuf/xUnit/Buf pins. .NET10 remains an active LTS channel; servicing information was checked against the [official .NET support policy](https://dotnet.microsoft.com/en-us/platform/support/policy/dotnet-core).

Buf 1.75.0 is a separately downloaded checksum-pinned tool, not bundled. Grpc.Tools 2.85.0 actually contains protoc 35.1; it generates C# for the newer Google.Protobuf 3.36.2 runtime under the supported older-generator/newer-runtime relationship. Both native compiler/plugin hashes are frozen and the actual compiler version is executed during packaging. Buf's version and built-in parser are separate from this C# generation toolchain. Compiler/runtime pairing, static FILE compatibility, ProtoJSON preservation and application semantics are separate checks. Test executables and build tools are not runtime components in the package SBOM.

## Architecture and limits

```mermaid
flowchart LR
  P1[Producer v1] --> G[Explicit semantic contract]
  P2[Producer v2] --> G
  G --> C1[Consumer v1]
  G --> C2[Consumer v2]
  C1 --> S[One PostgreSQL transaction]
  C2 --> S
  S --> I[Unique operation identity / digest / stored result]
  S --> M[Expand / bounded backfill / contract]
  O[Independent Python + SQL history oracle] --> I
```

The database row lock serializes this small example. A request has at most 16 KiB of Protobuf, eight active service slots, eight streams per connection and sixteen connections. One schema permits up to 4,096 committed effects, each 1..1,000,000 integer ticks. New milli-tick inputs must be exactly divisible by 1,000. This demonstrates safety under declared bounds, not throughput or availability.

`APPLIED` means a committed effect. `REPLAY` returns its original stored result. `CONFLICT` rejects identity reuse with a different normalized intent. `UNKNOWN` means a commit might have happened; resolve with the same identity and canonical request. A fence, parser success or capability enum is not caller authentication.

See [contract and migration stages](docs/CONTRACT.md), [decisions](docs/ADR.md), [failure/runbook](docs/RUNBOOK.md), [release evidence](docs/RELEASE.md), [notices](NOTICE.md) and [provenance](PROVENANCE.md).

Original code: MIT. Fresh synthetic implementation; private/shared assets and existing career materials are excluded.

[CI resource policy](docs/CI-POLICY.md): the workflow definition separates documentation checks from native validation. GitHub Actions is disabled. Published runtime tags and release assets remain unchanged.

## Architecture review

Read the [architecture case study](docs/ARCHITECTURE-CASE-STUDY.md) for the decision, rejected alternatives, failure examples, frozen-release evidence and short English/Persian introductions. Follow the [30-minute four-project review](https://github.com/pouriajamali/trading-execution-lab/blob/main/docs/FLAGSHIP-REVIEW.md) for a guided discussion. The [evidence index](docs/FLAGSHIP-EVIDENCE.json) separates runtime/tag CI from later documentation commits.

## Source-only semantic matrix

The newer source harness adds an opt-in [mixed semantic-tuple matrix](docs/SEMANTIC-MATRIX.md) over unchanged signed preview.2 Linux binaries. It separates parser success, semantic denial, full SQL/history conservation and logical blocked rollback. The complete flagged profile expects 15 cases/52 effects/3556 ticks; no-flag remains 14/50/1554. This extension is not in the existing preview.2 download. Execution requires actual file-bound input/profile/kernel admission; source inspection alone is no runtime PASS or new release.

Use the fixed project07 launcher and admitted identities/limits in the guide. Do not duplicate the baseline run or rebuild an old matrix input. Source tooling uses SDK10.0.404 and unit-only runtime10.0.15; native reproduction packages retain runtime10.0.14 and are distinct from frozen runtime inputs.

Ordinary PR/main validation uses no artifact/cache uploads. The workflow validates the complete declared proof set against a recursive closed JSON/XML contract before emitting unchanged bytes as bounded CE07_PUBLIC_PROOF_V2 job-log records. Both endpoints bind repository/run/attempt/job/source/OS/RID and the completed Linux profile; the summary is only an escaped index. Recorded repository log retention is 90 days, separate from artifact retention. [Transport bounds and independent recovery](docs/SEMANTIC-MATRIX.md#proof-transport-on-ordinary-source-validation) define the exact set, content limits and authenticated recovery route. Source/CI execution and actual hosted retrieval remain separately gated; account quota is UNKNOWN.

## Connection ownership correction

This version closes a newly allocated connection if opening fails or is cancelled. [Read the ownership decision, executable counterexamples and evidence limits](docs/CONNECTION-OWNERSHIP.md).

## Source readability and historical runtime

The ownership correction and C# layout changes have separate reviewable commits. Formatting preserves complete syntax, token text and values, comments and directives. It is not compiled-byte or performance equivalence evidence. The historical [v0.1.0-preview.1 runtime source](https://github.com/pouriajamali/contract-evolution-lab/tree/f9ac353b7c64526267c137b30368d0490ffe6bb0) remains pinned at `f9ac353b7c64526267c137b30368d0490ffe6bb0`; use the actual bundle manifest and release tag for this version's source.


Source-tool servicing (2026-11-19) retains .NET 10 LTS and C# 14: exact SDK10.0.404 builds the unit project with a test-only RuntimeFrameworkVersion10.0.15 override. SDK selection and installed runtime15 are checked separately in the same root before locked restore/build; the unit child executes with Disable roll-forward and its actual35-test XML must identify .NET10.0.15. Missing15 stops early; no runtime provisioning, alternate-root probe or fallback is enabled. Only the two unit-XML environment literals change in the closed proof schema; package/runtime14 and frozen M1 proof contracts remain unchanged. Fixed safe diagnostics and all-or-nothing proof framing remain. Historical M1 evidence belongs to its recorded source/runtime14, not this servicing change. GitHub Actions are prohibited by the owner; this maintenance uses local Windows validation and makes no new hosted CI, Linux execution or native package claim. Public proof-data consent remains separate from push/CI authority.

Framework-dependent unit restore/build disable unused runtime-pack downloads with the SDK-supported EnableRuntimePackDownload property. The exact installed runtime15 guard, locked NuGet dependencies, audit and signature checks remain; native package/runtime-pack production is unchanged.
