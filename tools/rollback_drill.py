"""Independent expectations for a rollback with two live gRPC versions."""

from concurrent.futures import ThreadPoolExecutor
import hashlib


def require(condition, message):
    if not condition:
        raise ValueError(message)


def exercise_rollback(invoke, encode, send, control, server, stop, old_url, new, new_url):
    # Literal ledger values are independent of protobuf, the C# policy and SQL output.
    seeds = (("seed-a", 3), ("seed-b", 5), ("seed-c", 7), ("seed-d", 11))
    expected = {}
    phases = []
    calls = []

    def snapshot(stage):
        raw = control("oracle")  # independent psql path, not the consumer's Oracle command
        require(raw["status"] == "OK", "Independent SQL query failed")
        state = raw["state"]
        rows = raw["effects"]
        actual = {}
        for row in rows:
            identity = row["operation_id"]
            require(identity in expected and identity not in actual, "Unexpected effect identity")
            ticks, result = expected[identity]
            digest = hashlib.sha256(f"effect-v1\n{identity}\nTICKS\n{ticks}\n".encode()).hexdigest()
            require(row["request_hash"] == digest, "Canonical intent hash changed")
            require(row["amount_ticks"] == ticks and row["receipt"] == result,
                    "Stored amount or first receipt changed")
            require(("amount_scaled" in row) == (stage == 1), "Unexpected SQL representation")
            if stage == 1 and row["amount_scaled"] is not None:
                require(row["amount_scaled"] == ticks * 1000, "Expanded amount is not equivalent")
            actual[identity] = {"id": identity, "ticks": ticks, "firstReceipt": result}
        require(set(actual) == set(expected), "Effect missing")
        total = sum(ticks for ticks, _ in expected.values())
        require((state["stage"], state["effects"], state["total"]) == (stage, len(expected), total),
                "Wrong SQL stage, effect count or total")
        return (state, rows), {
            "stage": stage,
            "effectCount": len(actual),
            "totalTicks": total,
            "backfilled": state["backfilled"],
            "scaledRows": sum(row.get("amount_scaled") is not None for row in rows),
            "pendingRows": sum(stage == 1 and row["amount_scaled"] is None for row in rows),
            "effects": [actual[identity] for identity in sorted(actual)],
        }

    def observe(phase, producer, consumer, identity, ticks, wire_case, url, path):
        reply = send(producer, url, path)
        require(reply["id"] == identity, "Reply changed operation identity")
        return {
            "phase": phase, "producer": producer, "consumer": consumer, "id": identity,
            "inputUnit": "milli-ticks" if wire_case == "guarded" else "ticks",
            "inputAmount": ticks * 1000 if wire_case == "guarded" else ticks,
            "status": reply["status"], "firstReceipt": reply["result"],
        }

    def concurrent_calls(phase, identity, ticks, requests, frames):
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = []
            for producer, consumer, wire_case in requests:
                url = old_url if consumer == 1 else new_url
                path = frames[producer, wire_case, ticks]
                futures.append(pool.submit(
                    observe, phase, producer, consumer, identity, ticks, wire_case, url, path
                ))
            results = [future.result() for future in futures]
        calls.extend(results)
        return results

    total = 0
    for identity, ticks in seeds:
        total += ticks
        path = encode(1, "legacy", identity, ticks)
        record = observe("seed", 1, 1, identity, ticks, "legacy", old_url, path)
        require((record["status"], record["firstReceipt"]) == ("APPLIED", str(total)),
                "Seed did not commit its expected total")
        calls.append(record)
        expected[identity] = (ticks, str(total))
    snapshot(0)
    require(invoke("consumer", 2, "expand")["status"] == "EXPAND_COMMITTED", "Expand failed")
    require(invoke("consumer", 2, "backfill", "2")["status"] == "BACKFILLED:2", "Partial backfill failed")

    identity = "shared-during-expand"
    native = encode(2, "guarded", identity, 13)
    race_frames = {(1, "legacy", 13): encode(1, "legacy", identity, 13), (2, "guarded", 13): native}
    race = concurrent_calls("race-expanded", identity, 13,
                            ((1, 1, "legacy"), (2, 2, "guarded")), race_frames)
    require(sorted(record["status"] for record in race) == ["APPLIED", "REPLAY"],
            "Concurrent equivalent requests must commit one effect")
    require(all(record["firstReceipt"] == "39" for record in race), "Concurrent receipts differ")
    expected[identity] = (13, "39")
    frames = {
        (producer, "additive", ticks): encode(producer, "additive", identity, ticks, suffix=f"-{ticks}")
        for producer in (1, 2) for ticks in (13, 14)
    }

    def check_routes(phase, stage):
        before, _ = snapshot(stage)
        pairs = (((1, 1, "additive"), (2, 2, "additive")),
                 ((2, 1, "additive"), (1, 2, "additive")))
        for ticks, status, result in ((13, "REPLAY", "39"), (14, "CONFLICT", "")):
            for routes in pairs:
                replies = concurrent_calls(phase, identity, ticks, routes, frames)
                require(all((reply["status"], reply["firstReceipt"]) == (status, result) for reply in replies),
                        f"{phase} did not preserve {status} on all four routes")
        denied, equivalent = concurrent_calls(phase, identity, 13,
                                               ((2, 1, "guarded"), (2, 2, "guarded")), race_frames)
        require((denied["status"], denied["firstReceipt"]) == ("DENIED", "") and
                (equivalent["status"], equivalent["firstReceipt"]) == ("REPLAY", "39"),
                "Native v2 semantics changed across rollback")
        after, summary = snapshot(stage)
        require(before == after, f"{phase} mutated SQL on replay, conflict or denial")
        phases.append({"name": phase, "readOnlyHistoryUnchanged": True, **summary})
        return summary

    expanded = check_routes("before-rollback", 1)
    require((expanded["backfilled"], expanded["scaledRows"], expanded["pendingRows"]) == (2, 3, 2),
            "Rollback must occur with both scaled and pending rows")

    stop(new)
    rollback = invoke("consumer", 2, "rollback", "ack-new-writers-stopped")["status"]
    require(rollback == "ROLLBACK_COMMITTED", "Partial-backfill rollback did not commit")
    _, reverted = snapshot(0)
    require(reverted["effects"] == expanded["effects"], "Rollback changed committed business history")
    _, new_url = server(2)
    check_routes("after-rollback", 0)

    next_identity = "shared-after-rollback"
    next_frames = {(producer, "additive", 17): encode(producer, "additive", next_identity, 17)
                   for producer in (1, 2)}
    race = concurrent_calls("race-reverted", next_identity, 17,
                            ((2, 1, "additive"), (1, 2, "additive")), next_frames)
    require(sorted(record["status"] for record in race) == ["APPLIED", "REPLAY"],
            "Concurrent legacy requests after rollback must commit one effect")
    require(all(record["firstReceipt"] == "56" for record in race), "After-rollback receipts differ")
    expected[next_identity] = (17, "56")
    _, final = snapshot(0)
    return {
        "schema": "contract-evolution/mid-migration-rollback/v1",
        "status": "PASS",
        "rollback": rollback,
        "businessHistoryPreserved": True,
        "phases": phases,
        "calls": calls,
        "final": final,
    }
