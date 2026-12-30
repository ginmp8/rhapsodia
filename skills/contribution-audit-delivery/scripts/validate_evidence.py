"""Check one bounded delivery chain. Never contact a provider."""
import argparse
from datetime import datetime, timezone
import json
import re

COVERAGE = ("complete", "partial", "truncated", "denied", "unavailable", "unknown")


class Invalid(ValueError):
    pass


def require(condition, reason="invalid evidence"):
    if not condition:
        raise Invalid(reason)


def unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "duplicate JSON field")
    return result


def instant(value):
    require(isinstance(value, str) and re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
        r"(?:\.[0-9]{1,6})?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])", value),
        "expected aware timestamp")
    # Python 3.10 accepts only three or six fractional digits.
    value = re.sub(r"\.[0-9]+", lambda m: m[0].ljust(7, "0"), value)
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)


def fields(row, names):
    require(isinstance(row, dict) and set(row) <= set(names.split()), "unexpected fields")


def identifier(value):
    return isinstance(value, str) and bool(value) and value.strip() == value and value.isprintable()


def assess(data):
    fields(data, "target cutoff observed_at coverage build include_deployments artifact events")
    cutoff, observed = instant(data["cutoff"]), instant(data["observed_at"])
    require(cutoff <= observed, "cutoff after observation")
    requested = data.get("include_deployments", False)
    require(type(requested) is bool)
    stages = ["build", "artifact", "deployment"] if requested else ["build"]
    coverage = data.get("coverage", {})
    fields(coverage, " ".join(stages))
    coverage = {key: coverage.get(key, "unknown") for key in stages}
    require(all(value in COVERAGE for value in coverage.values()))
    target = data["target"]
    fields(target, "repository sha run_id attempt artifact_id digest environment")
    build_keys = ("repository", "sha", "run_id", "attempt")
    require(all(identifier(target[k]) for k in build_keys))
    require(re.fullmatch("[0-9a-f]{40}(?:[0-9a-f]{24})?", target["sha"]))
    require(re.fullmatch("[1-9][0-9]*", target["attempt"]))
    if not requested:
        require(set(target) == set(build_keys) and "artifact" not in data and "events" not in data)
    receipt = dict(schema="contribution-audit-delivery/evidence-receipt-v1",
                   target=target, cutoff=data["cutoff"], observed_at=data["observed_at"],
                   coverage=coverage, build="unknown", events=[])
    pending = "unknown" if requested else "not-requested"
    receipt.update(artifact=pending, deployment=pending)

    def check(row, keys, extra):
        fields(row, " ".join(keys) + " time " + extra)
        for key in keys:
            if key in row:
                require(identifier(row[key]) and row[key] == target.get(key), "identity conflict")
        if "time" in row:
            when = instant(row["time"])
            require(when <= observed, "event after observation")
            return when

    build = data.get("build", {})
    built = check(build, build_keys, "source_kind result")
    require(build.get("source_kind", "unknown") in ("commit", "synthetic-pr-merge", "unknown"))
    result = build.get("result", "unknown")
    require(result in ("success", "failure", "unknown"))
    linked_build = (built and build.keys() >= set(build_keys) and coverage["build"] == "complete"
                    and build.get("source_kind") == "commit")
    if linked_build:
        receipt["build"] = result if built <= cutoff else "excluded-by-cutoff"
    if not requested:
        return receipt

    artifact_keys = build_keys + ("artifact_id", "digest")
    if "digest" in target:
        require(identifier(target["digest"]) and re.fullmatch("sha256:[0-9a-f]{64}", target["digest"]))
    for key in ("artifact_id", "environment"):
        if key in target:
            require(identifier(target[key]))
    artifact = data.get("artifact", {})
    produced = check(artifact, artifact_keys, "measured_digest")
    if "measured_digest" in artifact:
        require("digest" in artifact and artifact["measured_digest"] == artifact["digest"],
                "content digest conflict")
    if produced and artifact.keys() >= set(artifact_keys) and coverage["artifact"] == "complete":
        if produced > cutoff and linked_build:
            receipt["artifact"] = "excluded-by-cutoff"
        elif receipt["build"] == "success":
            receipt["artifact"] = "content-verified" if "measured_digest" in artifact else "metadata-only"

    events = data.get("events", [])
    require(isinstance(events, list))
    seen, timeline = {}, {}
    complete = coverage["deployment"] == "complete"
    event_keys = artifact_keys + ("environment",)
    all_known = True
    for event in events:
        when = check(event, event_keys, "id kind result")
        key = event.get("id")
        if "id" in event:
            require(identifier(key))
            require(key not in seen or seen[key] == event, "conflicting event ID")
            if key in seen:
                continue
            seen[key] = event
        kind, outcome = event.get("kind", "unknown"), event.get("result", "unknown")
        require(kind in ("deploy", "redeploy", "rollback", "unknown"))
        require(outcome in ("success", "failure", "unknown"))
        if produced and when:
            require(produced <= when, "event precedes artifact")
        linked = when and key and event.keys() >= set(event_keys)
        if not linked or "unknown" in (kind, outcome):
            all_known = False
            if not when or when <= cutoff:
                complete = False
        if linked:
            timeline[when, key] = event

    changes = {}
    for (when, key), event in sorted(timeline.items()):
        disposition = event.get("result", "unknown") if when <= cutoff else "excluded-by-cutoff"
        receipt["events"].append(dict(id=key, time=event["time"], kind=event.get("kind", "unknown"), disposition=disposition))
        if disposition == "success" and event.get("kind", "unknown") != "unknown":
            state = "rolled-back" if event.get("kind") == "rollback" else "deployed"
            require(changes.setdefault(when, state) == state, "ambiguous event order")
    if complete and receipt["artifact"] != "unknown" and timeline:
        if "deployed" in changes.values():
            receipt["deployment"] = changes[max(changes)]
        elif all_known and min(timeline)[0] > cutoff:
            receipt["deployment"] = "excluded-by-cutoff"
    return receipt


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    try:
        with open(parser.parse_args().input, encoding="utf-8") as stream:
            output = assess(json.load(stream, object_pairs_hook=unique))
    except (OSError, KeyError, ValueError, OverflowError, RecursionError) as exc:
        output = {"status": "invalid", "reason": str(exc) if isinstance(exc, Invalid) else "invalid bundle"}
    else:
        output["status"] = "unknown" if "unknown" in output.values() else "ready"
    print(json.dumps(output, sort_keys=True))
    raise SystemExit(0 if output["status"] == "ready" else 2)
