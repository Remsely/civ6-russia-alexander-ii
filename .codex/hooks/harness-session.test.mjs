import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { copyFileSync, mkdirSync, mkdtempSync, realpathSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";
import { harnessSessionOutput } from "./harness-session.mjs";

const hook = fileURLToPath(new URL("./harness-session.mjs", import.meta.url));
const build = fileURLToPath(new URL("../../art/build/", import.meta.url));

function event(source) {
    return { hook_event_name: "SessionStart", source };
}

function fixture(t) {
    mkdirSync(build, { recursive: true });
    const temp = realpathSync(build);
    const root = mkdtempSync(join(temp, "civ6-harness-session-"));
    t.after(() => {
        const target = realpathSync(root);
        assert.equal(dirname(target), temp);
        rmSync(target, { recursive: true });
    });
    function file(path, contents) {
        const target = join(root, path);
        mkdirSync(dirname(target), { recursive: true });
        writeFileSync(target, contents);
    }
    const state = {
        schema_version: 1,
        status: "active",
        task: "Проверка моргания",
        brief: "Сохраняем исходную модель. Судим по глазам с обоих ракурсов.",
        scene: { path: "art/3d/Alexander.blend", name: "Human", frame: 6 },
        last_verified: { label: "Проверка A/A", path: "art/build/head-v250/run.json" },
        rejected: ["Мировой ракурс вместо оси головы"],
        next_test: { description: "Снять открытие века", view: "eyes-angle", frame: 51 },
        evidence: ["art/build/head-v250/motion-holdout.png"],
    };
    file(state.scene.path, "fixture");
    file(state.last_verified.path, "{}");
    file(state.evidence[0], "fixture");
    return {
        root, state,
        write(value = state) {
            file("art/build/head-v250/harness-state.json", typeof value === "string" ? value : JSON.stringify(value));
        },
    };
}

test("restores an active state via the entrypoint starting outside the project root", t => {
    const { root, write } = fixture(t);
    write();
    const installed = join(root, ".codex", "hooks", "harness-session.mjs");
    mkdirSync(dirname(installed), { recursive: true });
    copyFileSync(hook, installed);
    const call = spawnSync(process.execPath, [installed], {
        input: JSON.stringify(event("startup")), cwd: dirname(root), encoding: "utf8",
    });
    assert.equal(call.status, 0, call.stderr);
    const result = JSON.parse(call.stdout).hookSpecificOutput;
    assert.equal(result.hookEventName, "SessionStart");
    assert.match(result.additionalContext, /Alexander\.blend · Human · кадр 6/);
    assert.match(result.additionalContext, /Проверка A\/A · art\/build\/head-v250\/run\.json/);
    assert.match(result.additionalContext, /Снять открытие века · ракурс eyes-angle · кадр 51/);
    assert.match(result.additionalContext, /Мировой ракурс вместо оси головы/);
    assert.match(result.additionalContext, /motion-holdout\.png/);
});

test("restores the same state after resuming and compacting a session", t => {
    const { root, write } = fixture(t);
    write();
    const resumed = harnessSessionOutput(event("resume"), root);
    assert.match(resumed.hookSpecificOutput.additionalContext, /Проверка моргания/);
    assert.deepEqual(harnessSessionOutput(event("compact"), root), resumed);
});

test("stays silent without an active state or on an unrelated event", t => {
    const { root, write } = fixture(t);
    assert.equal(harnessSessionOutput(event("startup"), root), undefined);
    write({ schema_version: 1, status: "inactive" });
    assert.equal(harnessSessionOutput(event("resume"), root), undefined);
    write("{broken");
    assert.equal(harnessSessionOutput(event("fork"), root), undefined);
    assert.equal(harnessSessionOutput({ hook_event_name: "PostToolUse", source: "startup" }, root), undefined);
});

test("reports damaged JSON and malformed active state without adding context", t => {
    const { root, state, write } = fixture(t);
    write("{broken");
    assert.deepEqual(harnessSessionOutput(event("compact"), root), {
        systemMessage: "Harness · art/build/head-v250/harness-state.json · не удалось прочитать JSON",
    });
    write({ ...state, next_test: { ...state.next_test, frame: "51" } });
    const invalid = harnessSessionOutput(event("resume"), root);
    assert.match(invalid.systemMessage, /next_test\.frame/);
    assert.equal(invalid.hookSpecificOutput, undefined);
});

test("rejects paths outside the project and unavailable artifacts", t => {
    const { root, state, write } = fixture(t);
    write({ ...state, scene: { ...state.scene, path: "../Alexander.blend" } });
    assert.match(harnessSessionOutput(event("startup"), root).systemMessage, /scene\.path/);
    write({ ...state, last_verified: { ...state.last_verified, path: "missing.json" } });
    assert.match(harnessSessionOutput(event("startup"), root).systemMessage, /last_verified\.path/);
});
