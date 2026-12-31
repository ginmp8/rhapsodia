"""SYNTHETIC MOCK TRACE TESTS ONLY — never runtime proof.

Every fixture record in this file is synthetic and carries ``"synthetic": true``.
The parser accepts supplied traces only; its output explicitly disclaims runtime
or cryptographic authenticity.  No real host logs, prompts or credentials are read.
"""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skills/adaptive-workflow-orchestration/scripts/observe_native_execution.py"

INPUT_DIGEST = hashlib.sha256(b"SYNTHETIC_SHARED_FIXTURE_INPUT").hexdigest()
PARENT_CODEX = "11111111-1111-4111-8111-111111111111"
STANDARDS_CODEX = "22222222-2222-4222-8222-222222222222"
SPEC_CODEX = "33333333-3333-4333-8333-333333333333"
OTHER_PARENT_CODEX = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
PARENT_COPILOT = "44444444-4444-4444-8444-444444444444"
AGENT_STANDARDS = "55555555-5555-4555-8555-555555555555"
AGENT_SPEC = "66666666-6666-4666-8666-666666666666"

TASK_STANDARDS = "synthetic-task-standards"
TASK_SPEC = "synthetic-task-spec"
READ_STANDARDS = "synthetic-read-standards"
READ_SPEC = "synthetic-read-spec"

SYNTHETIC_STANDARDS_OUTPUT = (
    "SYNTHETIC_STANDARDS_FINAL_OUTPUT_DO_NOT_EMIT " + INPUT_DIGEST
)
SYNTHETIC_SPEC_OUTPUT = (
    "SYNTHETIC_SPEC_FINAL_OUTPUT_DO_NOT_EMIT " + INPUT_DIGEST
)
SYNTHETIC_MARKERS = (
    "SYNTHETIC_PROMPT_DO_NOT_EMIT",
    "SYNTHETIC_OPAQUE_REASON_DO_NOT_EMIT",
    "SYNTHETIC_CREDENTIAL_DO_NOT_EMIT",
    "SYNTHETIC_PARENT_WORKSPACE",
    "SYNTHETIC_PARENT_SESSION_META",
    "SYNTHETIC_STANDARDS_FINAL_OUTPUT_DO_NOT_EMIT",
    "SYNTHETIC_SPEC_FINAL_OUTPUT_DO_NOT_EMIT",
)


CODEX_AXIS_MAP = json.dumps({"/root/standards": "standards", "/root/spec": "spec"})
COPILOT_AXIS_MAP = json.dumps({"standards": "standards", "spec": "spec"})
COPILOT_ACTUAL_AXIS_MAP = json.dumps({"standards-worker": "standards", "spec-worker": "spec"})
ACTUAL_STANDARDS_OUTPUT = INPUT_DIGEST
ACTUAL_SPEC_OUTPUT = INPUT_DIGEST


def codex_parent_records() -> list[dict]:
    return [
        {"type": "thread.started", "thread_id": PARENT_CODEX},
        {
            "type": "item.completed",
            "item": {
                "type": "collab_tool_call",
                "tool": "spawn_agent",
                "receiver_thread_ids": [STANDARDS_CODEX],
                "prompt": "SYNTHETIC_PROMPT_DO_NOT_EMIT",
                "credentials": "SYNTHETIC_CREDENTIAL_DO_NOT_EMIT",
            },
        },
        {
            "type": "item.completed",
            "item": {
                "type": "collab_tool_call",
                "tool": "spawn_agent",
                "receiver_thread_ids": [SPEC_CODEX],
                "prompt": "SYNTHETIC_PROMPT_DO_NOT_EMIT",
            },
        },
        {
            "type": "item.completed",
            "item": {
                "type": "collab_tool_call",
                "tool": "wait",
                "receiver_thread_ids": [STANDARDS_CODEX, SPEC_CODEX],
                "opaque_reason": "SYNTHETIC_OPAQUE_REASON_DO_NOT_EMIT",
            },
        },
    ]


def codex_parent_wait_all_records() -> list[dict]:
    records = codex_parent_records()
    records[-1] = {
        "type": "item.completed",
        "item": {
            "type": "collab_tool_call",
            "tool": "wait",
            "receiver_thread_ids": [],
            "opaque_reason": "SYNTHETIC_OPAQUE_REASON_DO_NOT_EMIT",
        },
    }
    return records


def codex_child_records(child_id: str, parent_id: str, agent_path: str,
                        output_text: str, agent_path_in_spawn: bool = False) -> list[dict]:
    payload: dict = {
        "id": child_id,
        "source": {"subagent": {"thread_spawn": {"parent_thread_id": parent_id}}},
    }
    if agent_path_in_spawn:
        payload["source"]["subagent"]["thread_spawn"]["agent_path"] = agent_path
    else:
        payload["agent_path"] = agent_path
    return [
        {"type": "session_meta", "payload": payload},
        {"type": "event_msg", "payload": {"type": "task_complete"}},
        {
            "type": "response_item",
            "payload": {
                "type": "message",
                "role": "assistant",
                "content": [{"type": "output_text", "text": output_text}],
            },
        },
    ]


def codex_parent_meta_payload() -> dict:
    return {
        "id": PARENT_CODEX,
        "cwd": "SYNTHETIC_PARENT_WORKSPACE",
        "origin": "SYNTHETIC_PARENT_SESSION_META",
    }


def codex_0180_parent_records(parent_payload: dict | None = None) -> list[dict]:
    return [
        {
            "type": "session_meta",
            "timestamp": "2026-12-31T00:00:00Z",
            "payload": copy.deepcopy(
                parent_payload if parent_payload is not None else codex_parent_meta_payload()
            ),
        },
        *codex_parent_records(),
    ]


def codex_separate_rollout_records(parent_payload: dict | None = None) -> list[dict]:
    return [
        {"type": "session_meta", "timestamp": "2026-12-31T00:00:00Z",
         "payload": copy.deepcopy(parent_payload or codex_parent_meta_payload())},
        {"type": "event_msg", "payload": {"type": "user_message", "message": "SYNTHETIC"}},
        {"type": "response_item", "payload": {"type": "message", "role": "assistant",
         "content": [{"type": "output_text", "text": "SYNTHETIC_PARENT_OUTPUT"}]}},
    ]


def codex_separate_child_records(child_id: str, parent_id: str, agent_path: str,
                                 output_text: str, parent_payload: dict) -> list[dict]:
    own = {
        "id": child_id,
        "source": {"subagent": {"thread_spawn": {
            "parent_thread_id": parent_id, "agent_path": agent_path,
        }}},
        "agent_path": agent_path,
    }
    inherited = copy.deepcopy(parent_payload)
    return [
        {"type": "session_meta", "timestamp": "2026-12-31T00:00:01Z", "payload": own},
        {"type": "session_meta", "timestamp": "2026-12-31T00:00:02Z", "payload": inherited},
        *codex_child_records(child_id, parent_id, agent_path, output_text)[1:],
    ]


def codex_0180_child_records(child_id: str, parent_id: str, agent_path: str,
                             output_text: str, parent_payload: dict | None = None,
                             inherited_payload: dict | None = None) -> list[dict]:
    inherited_source = inherited_payload
    if inherited_source is None:
        inherited_source = parent_payload if parent_payload is not None else codex_parent_meta_payload()
    inherited = copy.deepcopy(inherited_source)
    own_payload = {
        "id": child_id,
        "parent_thread_id": parent_id,
        "agent_path": agent_path,
    }
    return [
        {
            "type": "session_meta",
            "timestamp": "2026-12-31T00:00:01Z",
            "payload": own_payload,
        },
        {
            "type": "session_meta",
            "timestamp": "2026-12-31T00:00:02Z",
            "payload": inherited,
        },
        *codex_child_records(child_id, parent_id, agent_path, output_text)[1:],
    ]


def copilot_records() -> list[dict]:
    return [
        {"type": "session", "result": {"sessionId": PARENT_COPILOT}},
        {
            "type": "tool.execution_start",
            "data": {
                "toolName": "task",
                "toolCallId": TASK_STANDARDS,
                "arguments": {
                    "prompt": "SYNTHETIC_PROMPT_DO_NOT_EMIT",
                    "credentials": "SYNTHETIC_CREDENTIAL_DO_NOT_EMIT",
                },
            },
        },
        {
            "type": "tool.execution_start",
            "data": {
                "toolName": "task",
                "toolCallId": TASK_SPEC,
                "arguments": {"prompt": "SYNTHETIC_PROMPT_DO_NOT_EMIT"},
            },
        },
        {
            "type": "subagent.started",
            "data": {"toolCallId": TASK_STANDARDS, "agentDisplayName": "standards"},
        },
        {"type": "subagent.started", "toolCallId": TASK_SPEC, "agentDisplayName": "spec"},
        {
            "type": "subagent.completed",
            "data": {"toolCallId": TASK_STANDARDS, "agentDisplayName": "standards"},
        },
        {"type": "subagent.completed", "toolCallId": TASK_SPEC, "agentDisplayName": "spec"},
        {
            "type": "tool.execution_complete",
            "data": {
                "toolCallId": TASK_STANDARDS,
                "result": {
                    "content": "agent_id: " + AGENT_STANDARDS,
                    "opaque_reason": "SYNTHETIC_OPAQUE_REASON_DO_NOT_EMIT",
                },
            },
        },
        {
            "type": "tool.execution_complete",
            "data": {
                "toolCallId": TASK_SPEC,
                "result": {"content": "agent_id: " + AGENT_SPEC},
            },
        },
        {
            "type": "tool.execution_start",
            "data": {
                "toolName": "read_agent",
                "toolCallId": READ_STANDARDS,
                "arguments": {"agent_id": AGENT_STANDARDS},
            },
        },
        {
            "type": "tool.execution_start",
            "data": {
                "toolName": "read_agent",
                "toolCallId": READ_SPEC,
                "arguments": {"agent_id": AGENT_SPEC},
            },
        },
        {
            "type": "tool.execution_complete",
            "data": {
                "toolCallId": READ_STANDARDS,
                "result": {"content": SYNTHETIC_STANDARDS_OUTPUT},
            },
        },
        {
            "type": "tool.execution_complete",
            "data": {
                "toolCallId": READ_SPEC,
                "result": {"content": SYNTHETIC_SPEC_OUTPUT},
            },
        },
    ]


def copilot_actual_records(display_names: tuple[str, str] = ("standards-worker", "spec-worker")) -> list[dict]:
    standards_name, spec_name = display_names
    return [
        {"type": "session.start", "data": {"sessionId": PARENT_COPILOT, "version": 1}},
        {
            "type": "tool.execution_start",
            "data": {
                "toolName": "task",
                "toolCallId": TASK_STANDARDS,
                "arguments": {
                    "prompt": "SYNTHETIC_PROMPT_DO_NOT_EMIT",
                    "credentials": "SYNTHETIC_CREDENTIAL_DO_NOT_EMIT",
                },
            },
        },
        {
            "type": "tool.execution_start",
            "data": {
                "toolName": "task",
                "toolCallId": TASK_SPEC,
                "arguments": {"prompt": "SYNTHETIC_PROMPT_DO_NOT_EMIT"},
            },
        },
        {
            "type": "tool.execution_start",
            "data": {"toolName": "optional_probe", "toolCallId": "synthetic-optional-tool"},
        },
        {
            "type": "tool.execution_complete",
            "data": {
                "toolCallId": "synthetic-optional-tool",
                "result": {
                    "isError": True,
                    "content": "SYNTHETIC_CREDENTIAL_DO_NOT_EMIT denied",
                },
            },
        },
        {
            "type": "tool.execution_failed",
            "data": {
                "toolCallId": "synthetic-optional-tool",
                "error": "SYNTHETIC_OPAQUE_REASON_DO_NOT_EMIT",
            },
        },
        {
            "type": "subagent.started",
            "data": {"toolCallId": TASK_STANDARDS, "agentDisplayName": standards_name},
        },
        {
            "type": "subagent.started",
            "data": {"toolCallId": TASK_SPEC, "agentDisplayName": spec_name},
        },
        {
            "type": "subagent.completed",
            "data": {"toolCallId": TASK_STANDARDS, "agentDisplayName": standards_name},
        },
        {
            "type": "subagent.completed",
            "data": {"toolCallId": TASK_SPEC, "agentDisplayName": spec_name},
        },
        {
            "type": "tool.execution_complete",
            "data": {
                "toolCallId": TASK_STANDARDS,
                "result": {"content": "Agent started in background with agent_id: " + AGENT_STANDARDS},
            },
        },
        {
            "type": "tool.execution_complete",
            "data": {
                "toolCallId": TASK_SPEC,
                "result": {"content": "Agent started in background with agent_id: " + AGENT_SPEC},
            },
        },
        {
            "type": "tool.execution_start",
            "data": {
                "toolName": "read_agent",
                "toolCallId": READ_STANDARDS,
                "arguments": {"agent_id": AGENT_STANDARDS},
            },
        },
        {
            "type": "tool.execution_start",
            "data": {
                "toolName": "read_agent",
                "toolCallId": READ_SPEC,
                "arguments": {"agent_id": AGENT_SPEC},
            },
        },
        {
            "type": "tool.execution_complete",
            "data": {
                "toolCallId": READ_STANDARDS,
                "result": {"content": ACTUAL_STANDARDS_OUTPUT},
            },
        },
        {
            "type": "tool.execution_complete",
            "data": {"toolCallId": READ_SPEC, "result": {"content": ACTUAL_SPEC_OUTPUT}},
        },
        {"type": "result", "sessionId": PARENT_COPILOT, "exitCode": 0, "usage": {"input_tokens": 1}},
    ]


def copilot_actual_direct_records() -> list[dict]:
    return [
        {"type": "session.start", "data": {"sessionId": PARENT_COPILOT, "version": 1}},
        {
            "type": "tool.execution_complete",
            "data": {
                "toolCallId": "synthetic-optional-tool",
                "result": {"isError": True, "content": "SYNTHETIC_CREDENTIAL_DO_NOT_EMIT denied"},
            },
        },
        {"type": "result", "sessionId": PARENT_COPILOT, "exitCode": 0, "usage": {"input_tokens": 1}},
    ]


def recompute_copilot_trace_sha(path: Path, selected_ids: set[str], outputs: list[str]) -> str:
    """Independent replay of the documented Copilot selected-trace digest rule."""
    hasher = hashlib.sha256()
    for raw_line in path.read_bytes().splitlines(keepends=True):
        if not raw_line.strip():
            continue
        event = json.loads(raw_line.decode("utf-8"))
        data = event.get("data") if isinstance(event.get("data"), dict) else {}
        tool_call_id = data.get("toolCallId")
        if tool_call_id is None:
            tool_call_id = event.get("toolCallId")
        if isinstance(tool_call_id, str) and tool_call_id in selected_ids:
            hasher.update(raw_line)
    for output in outputs:
        hasher.update(output.encode("utf-8"))
    return hasher.hexdigest()


class SyntheticObservationParserTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.dir = Path(self.temp.name)

    def write_jsonl(self, name: str, records: list[dict]) -> Path:
        path = self.dir / name
        with path.open("w", encoding="utf-8", newline="\n") as handle:
            for record in records:
                event = copy.deepcopy(record)
                event["synthetic"] = True
                handle.write(json.dumps(event, separators=(",", ":")) + "\n")
        return path

    def write_raw_jsonl(self, name: str, text: str) -> Path:
        path = self.dir / name
        path.write_text(text, encoding="utf-8")
        return path

    def run_parser(self, *args, expect: int = 0):
        proc = subprocess.run(
            [sys.executable, "-I", "-S", "-B", str(SCRIPT), *map(str, args)],
            capture_output=True, text=True, timeout=20,
        )
        self.assertEqual(proc.returncode, expect, proc.stdout + proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual(report["schema"], "native-execution-observation/v1")
        self.assertEqual(report["evidence_label"], "supplied-trace")
        self.assertIn("not cryptographic authenticity", report["non_claim"])
        return report, proc

    def write_codex_positive(self):
        parent = self.write_jsonl("codex-parent.jsonl", codex_parent_records())
        standards = self.write_jsonl("codex-standards.jsonl", codex_child_records(
            STANDARDS_CODEX, PARENT_CODEX, "/root/standards", SYNTHETIC_STANDARDS_OUTPUT
        ))
        spec = self.write_jsonl("codex-spec.jsonl", codex_child_records(
            SPEC_CODEX, PARENT_CODEX, "/root/spec", SYNTHETIC_SPEC_OUTPUT,
            agent_path_in_spawn=True,
        ))
        return parent, standards, spec

    def write_codex_0180_positive(self, prefix: str = "codex-0180"):
        parent_payload = codex_parent_meta_payload()
        parent = self.write_jsonl(f"{prefix}-parent.jsonl", codex_0180_parent_records(parent_payload))
        standards = self.write_jsonl(f"{prefix}-standards.jsonl", codex_0180_child_records(
            STANDARDS_CODEX, PARENT_CODEX, "/root/standards", SYNTHETIC_STANDARDS_OUTPUT,
            parent_payload,
        ))
        spec = self.write_jsonl(f"{prefix}-spec.jsonl", codex_0180_child_records(
            SPEC_CODEX, PARENT_CODEX, "/root/spec", SYNTHETIC_SPEC_OUTPUT, parent_payload,
        ))
        return parent, standards, spec, parent_payload

    def test_codex_duplicate_keys_and_nonfinite_numbers_block_composed_evidence(self):
        parent, standards, spec = self.write_codex_positive()
        baseline, _ = self.run_parser(
            "--host", "codex", "--parent", parent, "--child", standards,
            "--child", spec, "--input-sha256", INPUT_DIGEST, "--axis-map-json", CODEX_AXIS_MAP,
        )
        self.assertEqual(baseline["status"], "verified")

        first_line = standards.read_text(encoding="utf-8").splitlines()[0]
        spec_first_line = spec.read_text(encoding="utf-8").splitlines()[0]
        duplicate_cases = {
            "child-id": first_line.replace(
                '"id":"' + STANDARDS_CODEX + '",',
                '"id":"' + STANDARDS_CODEX + '","id":"' + OTHER_PARENT_CODEX + '",', 1,
            ),
            "nested-agent-path": first_line.replace(
                '"agent_path":"/root/standards"',
                '"agent_path":"/root/standards","agent_path":"/root/spec"', 1,
            ),
            "nested-parent-thread": first_line.replace(
                '"parent_thread_id":"' + PARENT_CODEX + '"',
                '"parent_thread_id":"' + PARENT_CODEX + '","parent_thread_id":"' + OTHER_PARENT_CODEX + '"', 1,
            ),
        }
        inherited_parent, inherited_child, _, _ = self.write_codex_0180_positive("duplicate-inherited")
        inherited_line = inherited_child.read_text(encoding="utf-8").splitlines()[1]
        duplicate_cases["inherited-parent-payload"] = inherited_line.replace(
            '"id":"' + PARENT_CODEX + '"',
            '"id":"' + PARENT_CODEX + '","id":"' + OTHER_PARENT_CODEX + '"', 1,
        )
        for label, raw_line in duplicate_cases.items():
            with self.subTest(case=label):
                changed_parent, changed_standards = parent, standards
                changed_spec = spec
                if label == "inherited-parent-payload":
                    changed_parent = inherited_parent
                    changed_standards = self.write_raw_jsonl(
                        label + "-child.jsonl", inherited_child.read_text(encoding="utf-8")
                        .replace(inherited_line, raw_line, 1),
                    )
                else:
                    source_line = spec_first_line if label == "nested-agent-path" else raw_line
                    if label == "nested-agent-path":
                        source_line = source_line.replace(
                            '"agent_path":"/root/spec"',
                            '"agent_path":"/root/spec","agent_path":"/root/standards"', 1,
                        )
                        changed_spec = self.write_raw_jsonl(
                            label + "-child.jsonl", source_line + "\n"
                            + "\n".join(spec.read_text().splitlines()[1:]) + "\n",
                        )
                    else:
                        changed_standards = self.write_raw_jsonl(
                            label + "-child.jsonl", raw_line + "\n"
                            + "\n".join(standards.read_text().splitlines()[1:]) + "\n",
                        )
                report, proc = self.run_parser(
                    "--host", "codex", "--parent", changed_parent, "--child", changed_standards,
                    "--child", changed_spec, "--input-sha256", INPUT_DIGEST,
                    "--axis-map-json", CODEX_AXIS_MAP, expect=1,
                )
                self.assertEqual(report["status"], "blocked")
                self.assertIn("invalid_jsonl", " ".join(report["reasons"]))
                self.assertNotIn('"id":"', proc.stdout)

        for literal in ("Infinity", "1e400"):
            with self.subTest(number=literal):
                malformed = self.write_raw_jsonl(
                    "nonfinite-" + literal.replace("/", "_") + ".jsonl",
                    first_line[:-1] + ',"synthetic_number":' + literal + "}\n"
                    + "\n".join(standards.read_text().splitlines()[1:]) + "\n",
                )
                report, _ = self.run_parser(
                    "--host", "codex", "--parent", parent, "--child", malformed,
                    "--child", spec, "--input-sha256", INPUT_DIGEST,
                    "--axis-map-json", CODEX_AXIS_MAP, expect=1,
                )
                self.assertEqual(report["status"], "blocked")
                self.assertIn("child_invalid_jsonl", report["reasons"])

    def test_malformed_nesting_and_unhashable_identity_fields_return_structured_errors(self):
        parent, standards, spec = self.write_codex_positive()
        deep = self.write_raw_jsonl(
            "deep.jsonl", '{"type":"thread.started","thread_id":"' + PARENT_CODEX
            + '","nested":' + "[" * 1200 + "0" + "]" * 1200 + ',"synthetic":true}\n',
        )
        deep_report, deep_proc = self.run_parser(
            "--host", "codex", "--parent", deep, "--input-sha256", INPUT_DIGEST, expect=1,
        )
        self.assertEqual(deep_report["status"], "blocked")
        self.assertIn("parent_invalid_jsonl", deep_report["reasons"])
        self.assertEqual(deep_proc.stderr, "")

        unhashable_id = self.write_raw_jsonl(
            "unhashable-id.jsonl", '{"type":"thread.started","thread_id":[],"synthetic":true}\n',
        )
        id_report, id_proc = self.run_parser(
            "--host", "codex", "--parent", unhashable_id, "--input-sha256", INPUT_DIGEST, expect=1,
        )
        self.assertEqual(id_report["status"], "blocked")
        self.assertIn("invalid_parent_id", id_report["reasons"])
        self.assertEqual(id_proc.stderr, "")

        malformed_type = self.write_raw_jsonl(
            "unhashable-event-type.jsonl", '{"type":[],"synthetic":true}\n',
        )
        type_report, type_proc = self.run_parser(
            "--host", "copilot", "--parent", malformed_type, "--input-sha256", INPUT_DIGEST, expect=1,
        )
        self.assertEqual(type_report["status"], "blocked")
        self.assertIn("parent_invalid_jsonl", type_report["reasons"])
        self.assertEqual(type_proc.stderr, "")

    def test_codex_two_worker_trace_verifies_bindings_hashes_and_digest(self):
        parent, standards, spec = self.write_codex_positive()
        report, proc = self.run_parser(
            "--host", "codex", "--parent", parent, "--child", standards,
            "--child", spec, "--input-sha256", INPUT_DIGEST,
            "--axis-map-json", CODEX_AXIS_MAP,
        )
        self.assertEqual(report["host"], "codex")
        self.assertEqual(report["mode"], "composed")
        self.assertEqual(report["status"], "verified")
        self.assertEqual(report["reasons"], [])
        self.assertEqual(report["parent"], {"id": PARENT_CODEX})
        self.assertEqual(report["input"], {"sha256": INPUT_DIGEST, "matched_workers": 2})
        self.assertEqual(report["axes"], ["standards", "spec"])
        self.assertEqual(report["trace"]["ref"], str(parent))
        self.assertEqual(report["trace"]["sha256"], hashlib.sha256(parent.read_bytes()).hexdigest())
        workers = {worker["axis"]: worker for worker in report["workers"]}
        self.assertEqual(set(workers), {"standards", "spec"})
        self.assertEqual(workers["standards"]["native_executor"], {"kind": "thread", "id": STANDARDS_CODEX})
        self.assertEqual(workers["spec"]["native_executor"], {"kind": "thread", "id": SPEC_CODEX})
        self.assertEqual(workers["standards"]["trace"], {
            "ref": str(standards), "sha256": hashlib.sha256(standards.read_bytes()).hexdigest(),
        })
        self.assertEqual(workers["spec"]["trace"], {
            "ref": str(spec), "sha256": hashlib.sha256(spec.read_bytes()).hexdigest(),
        })
        self.assertEqual(workers["standards"]["output"]["sha256"],
                         hashlib.sha256(SYNTHETIC_STANDARDS_OUTPUT.encode("utf-8")).hexdigest())
        self.assertEqual(workers["spec"]["output"]["sha256"],
                         hashlib.sha256(SYNTHETIC_SPEC_OUTPUT.encode("utf-8")).hexdigest())
        self.assertTrue(all(worker["input_match"] is True for worker in workers.values()))
        self.assertTrue(all(worker["status"] == "complete" for worker in workers.values()))
        for marker in SYNTHETIC_MARKERS:
            self.assertNotIn(marker, proc.stdout)

    def test_codex_0180_ordered_inherited_parent_metadata_verifies_raw_hashes(self):
        parent, standards, spec, _ = self.write_codex_0180_positive()
        report, proc = self.run_parser(
            "--host", "codex", "--parent", parent, "--child", standards,
            "--child", spec, "--input-sha256", INPUT_DIGEST,
            "--axis-map-json", CODEX_AXIS_MAP,
        )
        self.assertEqual(report["status"], "verified")
        self.assertEqual(report["reasons"], [])
        self.assertEqual(report["axes"], ["standards", "spec"])
        self.assertEqual(
            report["trace"]["sha256"], hashlib.sha256(parent.read_bytes()).hexdigest()
        )
        workers = {worker["axis"]: worker for worker in report["workers"]}
        self.assertEqual(set(workers), {"standards", "spec"})
        self.assertEqual(workers["standards"]["trace"], {
            "ref": str(standards), "sha256": hashlib.sha256(standards.read_bytes()).hexdigest(),
        })
        self.assertEqual(workers["spec"]["trace"], {
            "ref": str(spec), "sha256": hashlib.sha256(spec.read_bytes()).hexdigest(),
        })
        self.assertTrue(all(worker["status"] == "complete" for worker in workers.values()))
        for marker in SYNTHETIC_MARKERS:
            self.assertNotIn(marker, proc.stdout)

    def test_codex_separate_rollout_parent_session_reproduction(self):
        parent_payload = codex_parent_meta_payload()
        parent = self.write_jsonl("separate-cli-dispatch.jsonl", codex_parent_wait_all_records())
        rollout = self.write_jsonl("separate-parent-rollout.jsonl",
                                   codex_separate_rollout_records(parent_payload))
        standards = self.write_jsonl("separate-standards.jsonl", codex_separate_child_records(
            STANDARDS_CODEX, PARENT_CODEX, "/root/standards",
            SYNTHETIC_STANDARDS_OUTPUT, parent_payload,
        ))
        spec = self.write_jsonl("separate-spec.jsonl", codex_separate_child_records(
            SPEC_CODEX, PARENT_CODEX, "/root/spec",
            SYNTHETIC_SPEC_OUTPUT, parent_payload,
        ))
        report, proc = self.run_parser(
            "--host", "codex", "--parent", parent, "--parent-session", rollout,
            "--child", standards, "--child", spec, "--input-sha256", INPUT_DIGEST,
            "--axis-map-json", CODEX_AXIS_MAP,
        )
        self.assertEqual(report["status"], "verified")
        self.assertEqual(report["parent"], {"id": PARENT_CODEX})
        self.assertEqual(report["trace"], {
            "ref": str(parent), "sha256": hashlib.sha256(parent.read_bytes()).hexdigest(),
        })
        self.assertEqual(report["parent_session_trace"], {
            "ref": str(rollout), "sha256": hashlib.sha256(rollout.read_bytes()).hexdigest(),
        })
        self.assertNotIn("SYNTHETIC_PARENT_OUTPUT", proc.stdout)

    def test_codex_parent_session_rejects_missing_duplicate_mismatched_invalid_and_alias(self):
        payload = codex_parent_meta_payload()
        parent = self.write_jsonl("separate-reject-cli.jsonl", codex_parent_wait_all_records())
        standards = self.write_jsonl("separate-reject-standards.jsonl", codex_separate_child_records(
            STANDARDS_CODEX, PARENT_CODEX, "/root/standards", SYNTHETIC_STANDARDS_OUTPUT, payload,
        ))
        spec = self.write_jsonl("separate-reject-spec.jsonl", codex_separate_child_records(
            SPEC_CODEX, PARENT_CODEX, "/root/spec", SYNTHETIC_SPEC_OUTPUT, payload,
        ))

        def observe(name, records, rollout_path=None, parent_path=None, host="codex"):
            rollout = rollout_path or self.write_jsonl(f"{name}-rollout.jsonl", records)
            report, _ = self.run_parser(
                "--host", host, "--parent", parent_path or parent,
                "--parent-session", rollout, "--child", standards, "--child", spec,
                "--input-sha256", INPUT_DIGEST, "--axis-map-json", CODEX_AXIS_MAP, expect=1,
            )
            return report

        report = observe("missing-meta", [{"type": "event_msg", "payload": {"type": "x"}}])
        self.assertIn("missing_parent_session_meta", report["reasons"])
        report = observe("duplicate-meta", codex_separate_rollout_records(payload)[:1] * 2)
        self.assertIn("duplicate_parent_session_meta", report["reasons"])
        report = observe("mismatched-meta", codex_separate_rollout_records({**payload, "id": OTHER_PARENT_CODEX}))
        self.assertIn("mismatched_parent_session_meta", report["reasons"])
        report = observe("invalid-meta", codex_separate_rollout_records({**payload, "id": True}))
        self.assertIn("invalid_parent_session_meta", report["reasons"])
        report = observe("alias", [], rollout_path=parent)
        self.assertIn("aliased_parent_session_trace", report["reasons"])
        report = observe("copilot-misuse", codex_separate_rollout_records(payload), host="copilot")
        self.assertIn("unexpected_parent_session_trace", report["reasons"])

        conflicting_cli = self.write_jsonl(
            "separate-conflicting-cli.jsonl", [*codex_parent_records(),
                {"type": "session_meta", "payload": payload}],
        )
        report = observe("conflicting-cli-meta", codex_separate_rollout_records(payload),
                         parent_path=conflicting_cli)
        self.assertIn("conflicting_parent_session_meta", report["reasons"])

    def test_codex_0180_inherited_metadata_rejects_ambiguous_or_unrelated_records(self):
        _, _, _, parent_payload = self.write_codex_0180_positive("reject-base")
        base_standards = codex_0180_child_records(
            STANDARDS_CODEX, PARENT_CODEX, "/root/standards", SYNTHETIC_STANDARDS_OUTPUT,
            parent_payload,
        )
        base_spec = codex_0180_child_records(
            SPEC_CODEX, PARENT_CODEX, "/root/spec", SYNTHETIC_SPEC_OUTPUT, parent_payload,
        )

        def observe(name, parent_records, standards_records, spec_records, axis_map=CODEX_AXIS_MAP):
            parent_path = self.write_jsonl(f"{name}-parent.jsonl", parent_records)
            standards_path = self.write_jsonl(f"{name}-standards.jsonl", standards_records)
            spec_path = self.write_jsonl(f"{name}-spec.jsonl", spec_records)
            return self.run_parser(
                "--host", "codex", "--parent", parent_path,
                "--child", standards_path, "--child", spec_path,
                "--input-sha256", INPUT_DIGEST, "--axis-map-json", axis_map, expect=1,
            )[0]

        forged = copy.deepcopy(base_standards)
        forged[1]["payload"]["origin"] = "SYNTHETIC_FORGED_PARENT_META"
        report = observe("forged", codex_0180_parent_records(parent_payload), forged, base_spec)
        self.assertEqual(report["status"], "blocked")
        self.assertIn("unrelated_session_meta", report["reasons"])

        duplicated_child_meta = copy.deepcopy(base_standards)
        duplicated_child_meta[1]["payload"] = copy.deepcopy(duplicated_child_meta[0]["payload"])
        report = observe(
            "duplicate-child-meta", codex_0180_parent_records(parent_payload),
            duplicated_child_meta, base_spec,
        )
        self.assertEqual(report["status"], "blocked")
        self.assertIn("unrelated_session_meta", report["reasons"])

        swapped = copy.deepcopy(base_standards)
        swapped[0], swapped[1] = swapped[1], swapped[0]
        report = observe("swapped", codex_0180_parent_records(parent_payload), swapped, base_spec)
        self.assertEqual(report["status"], "blocked")
        self.assertIn("child_matches_parent", report["reasons"])

        extra = copy.deepcopy(base_standards)
        extra.insert(2, {"type": "session_meta", "payload": copy.deepcopy(parent_payload)})
        report = observe("extra", codex_0180_parent_records(parent_payload), extra, base_spec)
        self.assertEqual(report["status"], "blocked")
        self.assertIn("duplicate_session_meta", report["reasons"])

        report = observe("missing-parent-meta", codex_parent_records(), base_standards, base_spec)
        self.assertEqual(report["status"], "blocked")
        self.assertIn("missing_parent_session_meta", report["reasons"])

        duplicated_parent = codex_0180_parent_records(parent_payload)
        duplicated_parent.insert(1, copy.deepcopy(duplicated_parent[0]))
        report = observe("duplicate-parent-meta", duplicated_parent, base_standards, base_spec)
        self.assertEqual(report["status"], "blocked")
        self.assertIn("duplicate_parent_session_meta", report["reasons"])

        invalid_parent = codex_0180_parent_records(parent_payload)
        invalid_parent[0]["payload"] = None
        report = observe("invalid-parent-meta", invalid_parent, base_standards, base_spec)
        self.assertEqual(report["status"], "blocked")
        self.assertIn("invalid_parent_session_meta", report["reasons"])

        mismatched_parent_payload = {**parent_payload, "id": OTHER_PARENT_CODEX}
        report = observe(
            "mismatched-parent-id", codex_0180_parent_records(mismatched_parent_payload),
            base_standards, base_spec,
        )
        self.assertEqual(report["status"], "blocked")
        self.assertIn("mismatched_parent_session_meta", report["reasons"])

        same_as_parent = codex_0180_child_records(
            PARENT_CODEX, PARENT_CODEX, "/root/standards", SYNTHETIC_STANDARDS_OUTPUT,
            parent_payload,
        )
        report = observe("child-is-parent", codex_0180_parent_records(parent_payload), same_as_parent, base_spec)
        self.assertEqual(report["status"], "blocked")
        self.assertIn("child_matches_parent", report["reasons"])

        missing_link = copy.deepcopy(base_standards)
        missing_link[0]["payload"].pop("parent_thread_id")
        report = observe("missing-child-parent-link", codex_0180_parent_records(parent_payload), missing_link, base_spec)
        self.assertEqual(report["status"], "blocked")
        self.assertIn("missing_parent_link", report["reasons"])

        conflicting_link = copy.deepcopy(base_standards)
        conflicting_link[0]["payload"]["source"] = {
            "subagent": {"thread_spawn": {"parent_thread_id": OTHER_PARENT_CODEX}}
        }
        report = observe(
            "conflicting-child-parent-link", codex_0180_parent_records(parent_payload),
            conflicting_link, base_spec,
        )
        self.assertEqual(report["status"], "blocked")
        self.assertIn("conflicting_parent_link", report["reasons"])

        conflicting_path = copy.deepcopy(base_standards)
        conflicting_path[0]["payload"]["source"] = {
            "subagent": {"thread_spawn": {"agent_path": "/root/spec"}}
        }
        report = observe("conflicting-child-path", codex_0180_parent_records(parent_payload), conflicting_path, base_spec)
        self.assertEqual(report["status"], "blocked")
        self.assertIn("conflicting_agent_path", report["reasons"])

        unrelated_child = codex_0180_child_records(
            OTHER_PARENT_CODEX, PARENT_CODEX, "/root/standards", SYNTHETIC_STANDARDS_OUTPUT,
            parent_payload,
        )
        report = observe("unrelated-child", codex_0180_parent_records(parent_payload), unrelated_child, base_spec)
        self.assertEqual(report["status"], "blocked")
        self.assertIn("unknown_child", report["reasons"])

        repeated = observe(
            "replayed-child", codex_0180_parent_records(parent_payload), base_standards, base_standards,
        )
        self.assertEqual(repeated["status"], "blocked")
        self.assertIn("duplicate_worker", repeated["reasons"])

        repeated_axis_map = json.dumps({"/root/standards": "same", "/root/spec": "same"})
        duplicate_axis = observe(
            "duplicate-axis", codex_0180_parent_records(parent_payload), base_standards, base_spec,
            repeated_axis_map,
        )
        self.assertEqual(duplicate_axis["status"], "blocked")
        self.assertIn("duplicate_axis", duplicate_axis["reasons"])

    def test_codex_0180_inherited_payload_match_is_type_sensitive(self):
        parent_payload = codex_parent_meta_payload()
        parent_payload["synthetic_number"] = 1
        forged_payload = {**parent_payload, "synthetic_number": True}
        parent = self.write_jsonl("typed-parent.jsonl", codex_0180_parent_records(parent_payload))
        standards = self.write_jsonl("typed-standards.jsonl", codex_0180_child_records(
            STANDARDS_CODEX, PARENT_CODEX, "/root/standards", SYNTHETIC_STANDARDS_OUTPUT,
            parent_payload, forged_payload,
        ))
        spec = self.write_jsonl("typed-spec.jsonl", codex_0180_child_records(
            SPEC_CODEX, PARENT_CODEX, "/root/spec", SYNTHETIC_SPEC_OUTPUT, parent_payload,
        ))
        report, _ = self.run_parser(
            "--host", "codex", "--parent", parent, "--child", standards,
            "--child", spec, "--input-sha256", INPUT_DIGEST,
            "--axis-map-json", CODEX_AXIS_MAP, expect=1,
        )
        self.assertEqual(report["status"], "blocked")
        self.assertIn("unrelated_session_meta", report["reasons"])

    def test_codex_legacy_single_meta_rejects_self_spawn_and_invalid_present_parent_meta(self):
        def observe(name, parent_records, child_id=STANDARDS_CODEX, expect=0):
            parent = self.write_jsonl(f"{name}-parent.jsonl", parent_records)
            standards = self.write_jsonl(f"{name}-standards.jsonl", codex_child_records(
                child_id, PARENT_CODEX, "/root/standards", SYNTHETIC_STANDARDS_OUTPUT,
            ))
            spec = self.write_jsonl(f"{name}-spec.jsonl", codex_child_records(
                SPEC_CODEX, PARENT_CODEX, "/root/spec", SYNTHETIC_SPEC_OUTPUT,
            ))
            return self.run_parser(
                "--host", "codex", "--parent", parent, "--child", standards,
                "--child", spec, "--input-sha256", INPUT_DIGEST,
                "--axis-map-json", CODEX_AXIS_MAP, expect=expect,
            )[0]

        self_spawn_parent = codex_parent_records()
        self_spawn_parent[1]["item"]["receiver_thread_ids"] = [PARENT_CODEX]
        self_spawn_parent[3]["item"]["receiver_thread_ids"] = [PARENT_CODEX, SPEC_CODEX]
        report = observe("legacy-self-spawn", self_spawn_parent, PARENT_CODEX, expect=1)
        self.assertEqual(report["status"], "blocked")
        self.assertIn("child_matches_parent", report["reasons"])

        duplicated_parent = codex_0180_parent_records()
        duplicated_parent.insert(1, copy.deepcopy(duplicated_parent[0]))
        report = observe("legacy-duplicate-parent-meta", duplicated_parent, expect=1)
        self.assertEqual(report["status"], "blocked")
        self.assertIn("duplicate_parent_session_meta", report["reasons"])

        mismatched_parent = codex_0180_parent_records({
            **codex_parent_meta_payload(), "id": OTHER_PARENT_CODEX,
        })
        report = observe("legacy-mismatched-parent-meta", mismatched_parent, expect=1)
        self.assertEqual(report["status"], "blocked")
        self.assertIn("mismatched_parent_session_meta", report["reasons"])

        # Legacy single-meta children remain valid when the parent has no meta.
        report = observe("legacy-without-parent-meta", codex_parent_records())
        self.assertEqual(report["status"], "verified")
        self.assertEqual(report["reasons"], [])

    def test_codex_0180_inherited_metadata_does_not_bypass_dispatch_wait_completion_or_input(self):
        parent, standards, spec, parent_payload = self.write_codex_0180_positive("requirements-base")
        standards_records = codex_0180_child_records(
            STANDARDS_CODEX, PARENT_CODEX, "/root/standards", SYNTHETIC_STANDARDS_OUTPUT,
            parent_payload,
        )
        spec_records = codex_0180_child_records(
            SPEC_CODEX, PARENT_CODEX, "/root/spec", SYNTHETIC_SPEC_OUTPUT, parent_payload,
        )

        no_wait_parent = self.write_jsonl(
            "requirements-no-wait-parent.jsonl", codex_0180_parent_records(parent_payload)[:-1],
        )
        no_wait_report, _ = self.run_parser(
            "--host", "codex", "--parent", no_wait_parent, "--child", standards,
            "--child", spec, "--input-sha256", INPUT_DIGEST, "--axis-map-json", CODEX_AXIS_MAP,
            expect=1,
        )
        self.assertEqual(no_wait_report["status"], "partial")
        self.assertIn("missing_wait", no_wait_report["reasons"])

        missing_complete_records = [
            record for record in standards_records
            if not (record.get("type") == "event_msg" and record.get("payload", {}).get("type") == "task_complete")
        ]
        missing_complete = self.write_jsonl("requirements-missing-complete.jsonl", missing_complete_records)
        missing_complete_report, _ = self.run_parser(
            "--host", "codex", "--parent", parent, "--child", missing_complete,
            "--child", spec, "--input-sha256", INPUT_DIGEST, "--axis-map-json", CODEX_AXIS_MAP,
            expect=1,
        )
        self.assertEqual(missing_complete_report["status"], "partial")
        self.assertIn("missing_task_complete", missing_complete_report["reasons"])

        wrong_pin = "0" * 64
        mismatch_report, _ = self.run_parser(
            "--host", "codex", "--parent", parent, "--child", standards, "--child", spec,
            "--input-sha256", wrong_pin, "--axis-map-json", CODEX_AXIS_MAP, expect=1,
        )
        self.assertEqual(mismatch_report["status"], "blocked")
        self.assertIn("input_digest_mismatch", mismatch_report["reasons"])

        no_dispatch_parent = self.write_jsonl(
            "requirements-no-dispatch-parent.jsonl", [{"type": "thread.started", "thread_id": PARENT_CODEX}],
        )
        no_dispatch_report, _ = self.run_parser(
            "--host", "codex", "--mode", "composed", "--parent", no_dispatch_parent,
            "--child", standards, "--child", spec, "--input-sha256", INPUT_DIGEST,
            "--axis-map-json", CODEX_AXIS_MAP, expect=1,
        )
        self.assertEqual(no_dispatch_report["status"], "blocked")
        self.assertIn("missing_dispatch", no_dispatch_report["reasons"])

    def test_copilot_two_worker_trace_verifies_links_order_and_selected_hashes(self):
        parent = self.write_jsonl("copilot-parent.jsonl", copilot_records())
        report, proc = self.run_parser(
            "--host", "copilot", "--parent", parent, "--input-sha256", INPUT_DIGEST,
            "--axis-map-json", COPILOT_AXIS_MAP,
        )
        self.assertEqual(report["host"], "copilot")
        self.assertEqual(report["mode"], "composed")
        self.assertEqual(report["status"], "verified")
        self.assertEqual(report["reasons"], [])
        self.assertEqual(report["parent"], {"id": PARENT_COPILOT})
        self.assertEqual(report["input"], {"sha256": INPUT_DIGEST, "matched_workers": 2})
        self.assertEqual(report["axes"], ["standards", "spec"])
        workers = {worker["axis"]: worker for worker in report["workers"]}
        self.assertEqual(set(workers), {"standards", "spec"})
        self.assertEqual(workers["standards"]["native_executor"], {"kind": "agent", "id": AGENT_STANDARDS})
        self.assertEqual(workers["spec"]["native_executor"], {"kind": "agent", "id": AGENT_SPEC})
        self.assertEqual(workers["standards"]["output"]["sha256"],
                         hashlib.sha256(SYNTHETIC_STANDARDS_OUTPUT.encode("utf-8")).hexdigest())
        self.assertEqual(workers["spec"]["output"]["sha256"],
                         hashlib.sha256(SYNTHETIC_SPEC_OUTPUT.encode("utf-8")).hexdigest())
        joint_ids = {TASK_STANDARDS, TASK_SPEC, READ_STANDARDS, READ_SPEC}
        expected_joint = recompute_copilot_trace_sha(
            parent, joint_ids, [SYNTHETIC_STANDARDS_OUTPUT, SYNTHETIC_SPEC_OUTPUT]
        )
        self.assertEqual(report["trace"], {"ref": str(parent), "sha256": expected_joint})
        expected_standards = recompute_copilot_trace_sha(
            parent, {TASK_STANDARDS, READ_STANDARDS}, [SYNTHETIC_STANDARDS_OUTPUT]
        )
        expected_spec = recompute_copilot_trace_sha(
            parent, {TASK_SPEC, READ_SPEC}, [SYNTHETIC_SPEC_OUTPUT]
        )
        self.assertEqual(workers["standards"]["trace"], {"ref": str(parent), "sha256": expected_standards})
        self.assertEqual(workers["spec"]["trace"], {"ref": str(parent), "sha256": expected_spec})
        self.assertTrue(all(worker["input_match"] is True for worker in workers.values()))
        self.assertTrue(all(worker["status"] == "complete" for worker in workers.values()))
        for marker in SYNTHETIC_MARKERS:
            self.assertNotIn(marker, proc.stdout)

    def test_direct_zero_native_starts_is_observation_only_for_both_hosts(self):
        codex_parent = self.write_jsonl(
            "codex-direct.jsonl", [{"type": "thread.started", "thread_id": PARENT_CODEX}]
        )
        codex_report, codex_proc = self.run_parser(
            "--host", "codex", "--parent", codex_parent, "--input-sha256", INPUT_DIGEST,
        )
        self.assertEqual(codex_report["mode"], "direct")
        self.assertEqual(codex_report["status"], "observed")
        self.assertEqual(codex_report["parent"], {"id": PARENT_CODEX})
        self.assertEqual(codex_report["workers"], [])
        self.assertEqual(codex_report["axes"], [])
        self.assertEqual(codex_report["input"]["matched_workers"], 0)
        self.assertIn("no worker fabricated", codex_report["observation"])
        self.assertNotIn('"native_executor"', codex_proc.stdout)

        copilot_parent = self.write_jsonl("copilot-direct.jsonl", [
            {"type": "session", "result": {"sessionId": PARENT_COPILOT}},
            {
                "type": "tool.execution_start",
                "data": {"toolName": "list_files", "toolCallId": "synthetic-direct-tool"},
            },
        ])
        copilot_report, _ = self.run_parser(
            "--host", "copilot", "--parent", copilot_parent, "--input-sha256", INPUT_DIGEST,
        )
        self.assertEqual(copilot_report["mode"], "direct")
        self.assertEqual(copilot_report["status"], "observed")
        self.assertEqual(copilot_report["parent"], {"id": PARENT_COPILOT})
        self.assertEqual(copilot_report["workers"], [])
        self.assertEqual(copilot_report["axes"], [])
        self.assertEqual(copilot_report["input"]["matched_workers"], 0)

    def test_no_spawn_negative_for_declared_composed_mode(self):
        codex_parent = self.write_jsonl(
            "codex-no-spawn.jsonl", [{"type": "thread.started", "thread_id": PARENT_CODEX}]
        )
        report, _ = self.run_parser(
            "--host", "codex", "--parent", codex_parent, "--input-sha256", INPUT_DIGEST,
            "--mode", "composed", expect=1,
        )
        self.assertEqual(report["status"], "blocked")
        self.assertIn("missing_dispatch", report["reasons"])
        self.assertEqual(report["workers"], [])

        copilot_parent = self.write_jsonl(
            "copilot-no-spawn.jsonl", [{"type": "session", "result": {"sessionId": PARENT_COPILOT}}]
        )
        report, _ = self.run_parser(
            "--host", "copilot", "--parent", copilot_parent, "--input-sha256", INPUT_DIGEST,
            "--mode", "composed", expect=1,
        )
        self.assertEqual(report["status"], "blocked")
        self.assertIn("missing_dispatch", report["reasons"])
        self.assertEqual(report["workers"], [])

    def test_codex_spawn_without_child_trace_is_not_verified(self):
        parent = self.write_jsonl("codex-parent.jsonl", codex_parent_records())
        report, _ = self.run_parser(
            "--host", "codex", "--parent", parent, "--input-sha256", INPUT_DIGEST,
            "--axis-map-json", CODEX_AXIS_MAP, expect=1,
        )
        self.assertEqual(report["status"], "partial")
        self.assertIn("missing_child_trace", report["reasons"])
        self.assertEqual(report["workers"], [])

    def test_missing_and_mismatched_input_are_rejected(self):
        parent, standards, spec = self.write_codex_positive()
        report, _ = self.run_parser(
            "--host", "codex", "--parent", parent, "--child", standards, "--child", spec, expect=1,
        )
        self.assertEqual(report["status"], "blocked")
        self.assertIn("missing_input_digest", report["reasons"])

        wrong_pin = "0" * 64
        report, _ = self.run_parser(
            "--host", "codex", "--parent", parent, "--child", standards, "--child", spec,
            "--input-sha256", wrong_pin, "--axis-map-json", CODEX_AXIS_MAP, expect=1,
        )
        self.assertEqual(report["status"], "blocked")
        self.assertIn("input_digest_mismatch", report["reasons"])
        self.assertEqual(report["input"]["matched_workers"], 0)

        copilot_mismatch_records = copy.deepcopy(copilot_records())
        for event in copilot_mismatch_records:
            if event.get("type") == "tool.execution_complete" and event.get("data", {}).get("toolCallId") == READ_SPEC:
                event["data"]["result"]["content"] = "no digest here"
        copilot_parent = self.write_jsonl("copilot-wrong-pin.jsonl", copilot_mismatch_records)
        report, _ = self.run_parser(
            "--host", "copilot", "--parent", copilot_parent, "--input-sha256", INPUT_DIGEST,
            "--axis-map-json", COPILOT_AXIS_MAP, expect=1,
        )
        self.assertEqual(report["status"], "blocked")
        self.assertIn("input_digest_mismatch", report["reasons"])

    def test_replayed_child_and_duplicate_spawn_are_rejected(self):
        parent, standards, _ = self.write_codex_positive()
        report, _ = self.run_parser(
            "--host", "codex", "--parent", parent, "--child", standards, "--child", standards,
            "--input-sha256", INPUT_DIGEST, "--axis-map-json", CODEX_AXIS_MAP, expect=1,
        )
        self.assertEqual(report["status"], "blocked")
        self.assertIn("duplicate_worker", report["reasons"])
        self.assertIn("missing_child_trace", report["reasons"])

        duplicated_parent = self.write_jsonl("codex-duplicate-parent.jsonl", [
            *codex_parent_records(),
            {
                "type": "item.completed",
                "item": {
                    "type": "collab_tool_call",
                    "tool": "spawn_agent",
                    "receiver_thread_ids": [STANDARDS_CODEX],
                },
            },
        ])
        spec = self.write_jsonl("codex-spec-duplicate.jsonl", codex_child_records(
            SPEC_CODEX, PARENT_CODEX, "/root/spec", SYNTHETIC_SPEC_OUTPUT
        ))
        report, _ = self.run_parser(
            "--host", "codex", "--parent", duplicated_parent, "--child", standards, "--child", spec,
            "--input-sha256", INPUT_DIGEST, "--axis-map-json", CODEX_AXIS_MAP, expect=1,
        )
        self.assertEqual(report["status"], "blocked")
        self.assertIn("duplicate_worker", report["reasons"])

    def test_cross_parent_and_wrong_host_are_rejected(self):
        parent, standards, _ = self.write_codex_positive()
        wrong_parent_spec = self.write_jsonl("codex-spec-cross-parent.jsonl", codex_child_records(
            SPEC_CODEX, OTHER_PARENT_CODEX, "/root/spec", SYNTHETIC_SPEC_OUTPUT
        ))
        report, _ = self.run_parser(
            "--host", "codex", "--parent", parent, "--child", standards, "--child", wrong_parent_spec,
            "--input-sha256", INPUT_DIGEST, "--axis-map-json", CODEX_AXIS_MAP, expect=1,
        )
        self.assertEqual(report["status"], "blocked")
        self.assertIn("cross_parent", report["reasons"])

        report, _ = self.run_parser(
            "--host", "copilot", "--parent", parent, "--input-sha256", INPUT_DIGEST, expect=1,
        )
        self.assertEqual(report["status"], "blocked")
        self.assertIn("wrong_host", report["reasons"])

        copilot_parent = self.write_jsonl("copilot-wrong-host.jsonl", copilot_records())
        report, _ = self.run_parser(
            "--host", "codex", "--parent", copilot_parent, "--input-sha256", INPUT_DIGEST, expect=1,
        )
        self.assertEqual(report["status"], "blocked")
        self.assertIn("wrong_host", report["reasons"])

    def test_missing_completion_reports_partial_for_both_hosts(self):
        parent, standards, spec = self.write_codex_positive()
        incomplete_records = [event for event in codex_child_records(
            STANDARDS_CODEX, PARENT_CODEX, "/root/standards", SYNTHETIC_STANDARDS_OUTPUT
        ) if not (event.get("type") == "event_msg" and event["payload"].get("type") == "task_complete")]
        incomplete_standards = self.write_jsonl("codex-standards-incomplete.jsonl", incomplete_records)
        report, _ = self.run_parser(
            "--host", "codex", "--parent", parent, "--child", incomplete_standards, "--child", spec,
            "--input-sha256", INPUT_DIGEST, "--axis-map-json", CODEX_AXIS_MAP, expect=1,
        )
        self.assertEqual(report["status"], "partial")
        self.assertIn("missing_task_complete", report["reasons"])
        workers = {worker["axis"]: worker for worker in report["workers"]}
        self.assertEqual(workers["standards"]["status"], "incomplete")
        self.assertEqual(workers["spec"]["status"], "complete")

        copilot_parent = self.write_jsonl("copilot-incomplete.jsonl", [
            event for event in copilot_records()
            if not (event.get("type") == "tool.execution_complete"
                    and event.get("data", {}).get("toolCallId") == READ_SPEC)
        ])
        report, _ = self.run_parser(
            "--host", "copilot", "--parent", copilot_parent, "--input-sha256", INPUT_DIGEST,
            "--axis-map-json", COPILOT_AXIS_MAP, expect=1,
        )
        self.assertEqual(report["status"], "partial")
        self.assertIn("missing_read_completion", report["reasons"])
        workers = {worker["axis"]: worker for worker in report["workers"]}
        self.assertEqual(workers["standards"]["status"], "complete")
        self.assertEqual(workers["spec"]["status"], "incomplete")

        missing_subagent_complete = self.write_jsonl("copilot-missing-subagent-complete.jsonl", [
            event for event in copilot_records()
            if not (event.get("type") == "subagent.completed" and event.get("toolCallId") == TASK_SPEC)
        ])
        report, _ = self.run_parser(
            "--host", "copilot", "--parent", missing_subagent_complete,
            "--input-sha256", INPUT_DIGEST, "--axis-map-json", COPILOT_AXIS_MAP, expect=1,
        )
        self.assertEqual(report["status"], "partial")
        self.assertIn("missing_subagent_completed", report["reasons"])

    def test_copilot_replay_duplicate_failed_and_order_are_rejected(self):
        records = copilot_records()
        duplicate_task = self.write_jsonl("copilot-duplicate-task.jsonl", [
            records[0], records[1], records[1], *records[2:]
        ])
        report, _ = self.run_parser(
            "--host", "copilot", "--parent", duplicate_task, "--input-sha256", INPUT_DIGEST,
            "--axis-map-json", COPILOT_AXIS_MAP, expect=1,
        )
        self.assertEqual(report["status"], "blocked")
        self.assertIn("duplicate_tool_call", report["reasons"])

        failed_records = copy.deepcopy(records)
        for event in failed_records:
            if event.get("type") == "subagent.completed" and event.get("toolCallId") == TASK_SPEC:
                event["data"] = {"toolCallId": TASK_SPEC, "agentDisplayName": "spec", "status": "failed"}
        failed = self.write_jsonl("copilot-failed.jsonl", failed_records)
        report, _ = self.run_parser(
            "--host", "copilot", "--parent", failed, "--input-sha256", INPUT_DIGEST,
            "--axis-map-json", COPILOT_AXIS_MAP, expect=1,
        )
        self.assertEqual(report["status"], "blocked")
        self.assertIn("failed_worker", report["reasons"])

        reordered = copy.deepcopy(records)
        read_start = next(event for event in reordered
                          if event.get("type") == "tool.execution_start"
                          and event.get("data", {}).get("toolName") == "read_agent")
        reordered_before_dispatch = [reordered[0], read_start, *[e for e in reordered[1:] if e is not read_start]]
        early_read = self.write_jsonl("copilot-early-read.jsonl", reordered_before_dispatch)
        report, _ = self.run_parser(
            "--host", "copilot", "--parent", early_read, "--input-sha256", INPUT_DIGEST,
            "--axis-map-json", COPILOT_AXIS_MAP, expect=1,
        )
        self.assertEqual(report["status"], "blocked")
        self.assertIn("read_before_dispatch", report["reasons"])

    def test_codex_actual_wait_all_marker_verifies_composed_trace(self):
        parent = self.write_jsonl("codex-parent-wait-all.jsonl", codex_parent_wait_all_records())
        standards = self.write_jsonl("codex-standards-wait-all.jsonl", codex_child_records(
            STANDARDS_CODEX, PARENT_CODEX, "/root/standards", SYNTHETIC_STANDARDS_OUTPUT
        ))
        spec = self.write_jsonl("codex-spec-wait-all.jsonl", codex_child_records(
            SPEC_CODEX, PARENT_CODEX, "/root/spec", SYNTHETIC_SPEC_OUTPUT,
            agent_path_in_spawn=True,
        ))
        report, proc = self.run_parser(
            "--host", "codex", "--parent", parent, "--child", standards, "--child", spec,
            "--input-sha256", INPUT_DIGEST, "--axis-map-json", CODEX_AXIS_MAP,
        )
        self.assertEqual(report["status"], "verified")
        self.assertEqual(report["reasons"], [])
        self.assertEqual(report["axes"], ["standards", "spec"])
        workers = {worker["axis"]: worker for worker in report["workers"]}
        self.assertTrue(all(worker["status"] == "complete" for worker in workers.values()))
        for marker in SYNTHETIC_MARKERS:
            self.assertNotIn(marker, proc.stdout)

    def test_codex_wait_all_order_and_unknown_targets_are_rejected(self):
        records = codex_parent_records()
        wait = records[-1]
        early_parent = self.write_jsonl(
            "codex-wait-before-dispatch.jsonl", [records[0], wait, records[1], records[2]]
        )
        report, _ = self.run_parser(
            "--host", "codex", "--parent", early_parent, "--input-sha256", INPUT_DIGEST,
            "--axis-map-json", CODEX_AXIS_MAP, expect=1,
        )
        self.assertEqual(report["status"], "blocked")
        self.assertIn("dispatch_after_wait", report["reasons"])

        unknown_records = copy.deepcopy(codex_parent_wait_all_records())
        unknown_records[-1]["item"]["receiver_thread_ids"] = [OTHER_PARENT_CODEX]
        unknown_parent = self.write_jsonl("codex-wait-unknown.jsonl", unknown_records)
        report, _ = self.run_parser(
            "--host", "codex", "--parent", unknown_parent, "--input-sha256", INPUT_DIGEST,
            "--axis-map-json", CODEX_AXIS_MAP, expect=1,
        )
        self.assertEqual(report["status"], "blocked")
        self.assertIn("unknown_wait_target", report["reasons"])

    def test_copilot_actual_session_start_result_shape_verifies_observation(self):
        parent = self.write_jsonl("copilot-actual.jsonl", copilot_actual_records())
        report, proc = self.run_parser(
            "--host", "copilot", "--parent", parent, "--input-sha256", INPUT_DIGEST,
            "--axis-map-json", COPILOT_ACTUAL_AXIS_MAP,
        )
        self.assertEqual(report["status"], "verified")
        self.assertEqual(report["session_format"], "actual")
        self.assertEqual(report["reasons"], [])
        self.assertEqual(report["parent"], {"id": PARENT_COPILOT})
        self.assertEqual(report["axes"], ["standards", "spec"])
        workers = {worker["axis"]: worker for worker in report["workers"]}
        self.assertEqual(workers["standards"]["native_executor"],
                         {"kind": "agent", "id": AGENT_STANDARDS})
        self.assertEqual(workers["spec"]["native_executor"],
                         {"kind": "agent", "id": AGENT_SPEC})
        self.assertTrue(all(worker["status"] == "complete" for worker in workers.values()))
        self.assertTrue(all(worker["input_match"] is True for worker in workers.values()))
        self.assertEqual(workers["standards"]["output"]["sha256"],
                         hashlib.sha256(ACTUAL_STANDARDS_OUTPUT.encode("utf-8")).hexdigest())
        joint_ids = {TASK_STANDARDS, TASK_SPEC, READ_STANDARDS, READ_SPEC}
        expected_joint = recompute_copilot_trace_sha(
            parent, joint_ids, [ACTUAL_STANDARDS_OUTPUT, ACTUAL_SPEC_OUTPUT]
        )
        self.assertEqual(report["trace"], {"ref": str(parent), "sha256": expected_joint})
        for marker in SYNTHETIC_MARKERS:
            self.assertNotIn(marker, proc.stdout)

    def test_copilot_actual_direct_session_is_observed_without_axis_map(self):
        parent = self.write_jsonl("copilot-actual-direct.jsonl", copilot_actual_direct_records())
        report, proc = self.run_parser(
            "--host", "copilot", "--parent", parent, "--input-sha256", INPUT_DIGEST,
        )
        self.assertEqual(report["mode"], "direct")
        self.assertEqual(report["status"], "observed")
        self.assertEqual(report["session_format"], "actual")
        self.assertEqual(report["parent"], {"id": PARENT_COPILOT})
        self.assertEqual(report["workers"], [])
        self.assertEqual(report["axes"], [])
        for marker in SYNTHETIC_MARKERS:
            self.assertNotIn(marker, proc.stdout)

    def test_copilot_actual_session_mismatch_and_exit_status_are_rejected(self):
        mismatch = copilot_actual_records()
        next(event for event in mismatch if event.get("type") == "result")["sessionId"] = (
            "99999999-9999-4999-8999-999999999999"
        )
        mismatch_parent = self.write_jsonl("copilot-session-mismatch.jsonl", mismatch)
        report, _ = self.run_parser(
            "--host", "copilot", "--parent", mismatch_parent, "--input-sha256", INPUT_DIGEST,
            "--axis-map-json", COPILOT_ACTUAL_AXIS_MAP, expect=1,
        )
        self.assertEqual(report["status"], "blocked")
        self.assertIn("parent_mismatch", report["reasons"])

        nonzero = copilot_actual_records()
        next(event for event in nonzero if event.get("type") == "result")["exitCode"] = 1
        nonzero_parent = self.write_jsonl("copilot-nonzero-exit.jsonl", nonzero)
        report, _ = self.run_parser(
            "--host", "copilot", "--parent", nonzero_parent, "--input-sha256", INPUT_DIGEST,
            "--axis-map-json", COPILOT_ACTUAL_AXIS_MAP, expect=1,
        )
        self.assertEqual(report["status"], "blocked")
        self.assertIn("nonzero_exit", report["reasons"])

        missing_result = [
            event for event in copilot_actual_records() if event.get("type") != "result"
        ]
        missing_result_parent = self.write_jsonl("copilot-missing-result.jsonl", missing_result)
        report, _ = self.run_parser(
            "--host", "copilot", "--parent", missing_result_parent, "--input-sha256", INPUT_DIGEST,
            "--axis-map-json", COPILOT_ACTUAL_AXIS_MAP, expect=1,
        )
        self.assertEqual(report["status"], "blocked")
        self.assertIn("missing_result", report["reasons"])

    def test_axis_mapping_is_generic_and_required_for_composed_traces(self):
        codex_parent = self.write_jsonl("codex-arbitrary-parent.jsonl", codex_parent_wait_all_records())
        codex_alpha = self.write_jsonl("codex-alpha.jsonl", codex_child_records(
            STANDARDS_CODEX, PARENT_CODEX, "/workers/alpha", SYNTHETIC_STANDARDS_OUTPUT
        ))
        codex_beta = self.write_jsonl("codex-beta.jsonl", codex_child_records(
            SPEC_CODEX, PARENT_CODEX, "/workers/beta", SYNTHETIC_SPEC_OUTPUT
        ))
        codex_map = json.dumps({"/workers/alpha": "security", "/workers/beta": "performance"})
        report, _ = self.run_parser(
            "--host", "codex", "--parent", codex_parent, "--child", codex_alpha,
            "--child", codex_beta, "--input-sha256", INPUT_DIGEST,
            "--axis-map-json", codex_map,
        )
        self.assertEqual(report["status"], "verified")
        self.assertEqual(report["axes"], ["security", "performance"])
        self.assertEqual(report["reasons"], [])

        copilot_parent = self.write_jsonl(
            "copilot-arbitrary-parent.jsonl",
            copilot_actual_records(("alpha-worker", "beta-worker")),
        )
        copilot_map = json.dumps({"alpha-worker": "security", "beta-worker": "performance"})
        report, _ = self.run_parser(
            "--host", "copilot", "--parent", copilot_parent, "--input-sha256", INPUT_DIGEST,
            "--axis-map-json", copilot_map,
        )
        self.assertEqual(report["status"], "verified")
        self.assertEqual(report["axes"], ["security", "performance"])
        self.assertEqual(report["reasons"], [])

        report, _ = self.run_parser(
            "--host", "codex", "--parent", codex_parent, "--child", codex_alpha,
            "--child", codex_beta, "--input-sha256", INPUT_DIGEST, expect=1,
        )
        self.assertEqual(report["status"], "blocked")
        self.assertIn("missing_axis_map", report["reasons"])

        report, _ = self.run_parser(
            "--host", "codex", "--parent", codex_parent, "--child", codex_alpha,
            "--child", codex_beta, "--input-sha256", INPUT_DIGEST,
            "--axis-map-json", json.dumps({"/workers/alpha": "security"}), expect=1,
        )
        self.assertEqual(report["status"], "blocked")
        self.assertIn("axis_map_count_mismatch", report["reasons"])

    def test_bounded_input_and_cli_paths_are_explicit(self):
        parent = self.write_jsonl("codex-bounded.jsonl", codex_parent_records())
        report, _ = self.run_parser(
            "--host", "codex", "--parent", parent, "--input-sha256", INPUT_DIGEST,
            "--max-lines", "2", expect=1,
        )
        self.assertEqual(report["status"], "blocked")
        self.assertIn("parent_bound_exceeded", report["reasons"])
        missing = self.dir / "does-not-exist.jsonl"
        report, _ = self.run_parser(
            "--host", "codex", "--parent", missing, "--input-sha256", INPUT_DIGEST, expect=1,
        )
        self.assertEqual(report["status"], "blocked")
        self.assertIn("parent_unreadable", report["reasons"])


if __name__ == "__main__":
    unittest.main()
