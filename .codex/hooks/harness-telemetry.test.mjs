import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { copyFileSync, existsSync, mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync, symlinkSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";
import { recordModelRequest } from "./harness-telemetry.mjs";

const hook = fileURLToPath(new URL("./harness-telemetry.mjs", import.meta.url));
const build = fileURLToPath(new URL("../../art/build/", import.meta.url));
const journalDirectory = "art/build/head-v250/harness-trials/telemetry";
const timestamp = new Date("2026-01-01T00:00:00.000Z");
const event = {
    hook_event_name: "PostModelRequest",
    status: "completed",
    model: "gpt-6.2-sol",
    agent_type: "reviewer",
    token_usage: {
        input_tokens: 144, cached_input_tokens: 0, cache_write_input_tokens: 32,
        output_tokens: 55, reasoning_output_tokens: 5, total_tokens: 199,
        codex_rollout_budget_units: 100,
    },
    error: "do not save this error",
    prompt: "do not save this prompt",
    response: "do not save this response",
    request_id: "request-a",
    response_id: "response-a",
    agent_id: "agent-a",
    turn_id: "turn-a",
    session_id: "session-a",
};

function fixture(t) {
    mkdirSync(build, { recursive: true });
    const parent = realpathSync(build);
    const root = mkdtempSync(join(parent, "civ6-harness-telemetry-"));
    t.after(() => {
        const target = realpathSync(root);
        assert.equal(dirname(target), parent);
        rmSync(target, { recursive: true });
    });
    return root;
}

test("persists only the allowed per-attempt fields and retains known zero counts", t => {
    const root = fixture(t);
    recordModelRequest(root, "trial-2_", event, timestamp);
    recordModelRequest(root, "trial-2_", { ...event, status: "failed", token_usage: null }, timestamp);
    const lines = readFileSync(join(root, journalDirectory, "trial-trial-2_.jsonl"), "utf8").trim().split("\n").map(JSON.parse);
    assert.deepEqual(lines, [
        {
            schema_version: 1, trial: "trial-2_", recorded_at: timestamp.toISOString(),
            model: "gpt-6.2-sol", role: "reviewer", status: "completed",
            token_usage: {
                input_tokens: 144, cached_input_tokens: 0, cache_write_input_tokens: 32,
                output_tokens: 55, reasoning_output_tokens: 5, total_tokens: 199,
            },
        },
        {
            schema_version: 1, trial: "trial-2_", recorded_at: timestamp.toISOString(),
            model: "gpt-6.2-sol", role: "reviewer", status: "failed", token_usage: null,
        },
    ]);
});

test("leaves unavailable usage null and filters invalid counters and labels", t => {
    const root = fixture(t);
    recordModelRequest(root, "cancelled", {
        ...event, status: "cancelled", model: "gpt test\nsecret", agent_type: null,
        token_usage: { input_tokens: -5, output_tokens: "1", cached_input_tokens: 0 },
    }, timestamp);
    const line = JSON.parse(readFileSync(join(root, journalDirectory, "trial-cancelled.jsonl"), "utf8"));
    assert.equal(line.model, null);
    assert.equal(line.role, null);
    assert.deepEqual(line.token_usage, { cached_input_tokens: 0 });
    assert.equal(line.status, "cancelled");
});

test("has no filesystem effects without opt-in or for unexpected events", t => {
    const root = fixture(t);
    recordModelRequest(root, undefined, event, timestamp);
    recordModelRequest(root, "../../escape", event, timestamp);
    recordModelRequest(root, "trial-1", { ...event, hook_event_name: "PreModelRequest" }, timestamp);
    recordModelRequest(root, "trial-1", { ...event, status: "unknown" }, timestamp);
    assert.ok(!existsSync(join(root, "art")));
});

test("refuses a redirected path and an oversized existing journal", t => {
    const root = fixture(t);
    const target = join(root, "target");
    mkdirSync(target);
    symlinkSync(target, join(root, "art"), process.platform === "win32" ? "junction" : "dir");
    assert.throws(() => recordModelRequest(root, "trial-1", event, timestamp), /not local/);
    assert.ok(!existsSync(join(target, "build")));
    const capped = fixture(t);
    const path = join(capped, journalDirectory, "trial-capped.jsonl");
    mkdirSync(dirname(path), { recursive: true });
    const full = Buffer.alloc(1024 * 1024, 0x61);
    writeFileSync(path, full);
    assert.throws(() => recordModelRequest(capped, "capped", event, timestamp), /size limit/);
    assert.deepEqual(readFileSync(path), full);
});

test("uses the configured environment to opt into the entrypoint", t => {
    const root = fixture(t);
    const script = join(root, ".codex/hooks/harness-telemetry.mjs");
    mkdirSync(dirname(script), { recursive: true });
    copyFileSync(hook, script);
    const absent = spawnSync(process.execPath, [script], {
        cwd: dirname(root), input: "invalid JSON", encoding: "utf8",
        env: { ...process.env, CIV6_HARNESS_TRIAL_ID: "" },
    });
    assert.equal(absent.status, 0, absent.stderr);
    assert.equal(absent.stdout, "");
    assert.ok(!existsSync(join(root, "art")));
    const enabled = spawnSync(process.execPath, [script], {
        cwd: dirname(root), input: JSON.stringify(event), encoding: "utf8",
        env: { ...process.env, CIV6_HARNESS_TRIAL_ID: "fixture" },
    });
    assert.equal(enabled.status, 0, enabled.stderr);
    assert.equal(enabled.stdout, "");
    const recorded = JSON.parse(readFileSync(join(root, journalDirectory, "trial-fixture.jsonl"), "utf8"));
    assert.equal(recorded.trial, "fixture");
    assert.equal(recorded.token_usage.total_tokens, 199);
});
