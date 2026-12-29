import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

const script = fileURLToPath(new URL("./blender-compare.mjs", import.meta.url));
const build = fileURLToPath(new URL("../../art/build/", import.meta.url));
const command = '& ".venv/Scripts/python.exe" tools/blend.py compare a.blend b.blend';

function invoke(response, toolCommand = command) {
    const call = spawnSync(process.execPath, [script], {
        input: JSON.stringify({
            hook_event_name: "PostToolUse", tool_name: "Bash",
            tool_input: { command: toolCommand }, tool_response: response,
        }),
        encoding: "utf8",
    });
    assert.equal(call.status, 0, call.stderr);
    return call.stdout.trim() ? JSON.parse(call.stdout) : null;
}

function fixture(t, { motion = false } = {}) {
    mkdirSync(build, { recursive: true });
    const run = mkdtempSync(join(build, "blender-hook-test-"));
    t.after(() => rmSync(run, { recursive: true, force: true }));
    function artifact(name) {
        const path = join(run, name);
        mkdirSync(dirname(path), { recursive: true });
        writeFileSync(path, "fixture");
        return { path, bytes: Buffer.byteLength("fixture") };
    }
    function side(name) {
        return {
            cameras: artifact(join(name, "cameras.json")),
            render_report: artifact(join(name, "render.json")),
            images: motion ? { "blink-closed": artifact(join(name, "blink-closed.png")) }
                : { front: artifact(join(name, "front.png")) },
            guides: { front: artifact(join(name, "front.guides.json")) },
            surface_pins: artifact(join(name, "surface-pins.json")),
            sections: artifact(join(name, "sections.json")),
        };
    }
    const stamp = new Date().toISOString();
    const data = JSON.stringify({
        schema_version: 1, status: "passed", views: ["front"],
        started_at: stamp, completed_at: stamp,
        comparison: artifact("comparison.png"), guides: artifact("guides.png"),
        surface_pins: artifact("surface-pins.png"), sections: artifact("sections.png"),
        renders: { before: side("before"), after: side("after") },
        ...(motion && {
            motion_shots: [{ id: "blink-closed", held_out: true }],
            motion_holdout: artifact("motion-holdout.png"),
        }),
    });
    const manifest = join(run, "run.json");
    writeFileSync(manifest, data);
    const receipt = "BLEND_COMPARE_RESULT " + JSON.stringify({
        manifest, sha256: createHash("sha256").update(data).digest("hex"),
    });
    return { run, manifest, data, receipt };
}

test("only reacts to a Blender comparison", () => {
    assert.equal(invoke("anything", "Write-Host tools/blend.py compare"), null);
    assert.equal(invoke("anything", "python tools/blend.py audit a.blend"), null);
});

test("returns context when a comparison and its guides are complete", t => {
    const { receipt } = fixture(t);
    const result = invoke("Output:\n" + receipt + "\n");
    assert.match(result.hookSpecificOutput.additionalContext, /comparison verified \(1 views\)/);
});

test("reports a missing frame", t => {
    const { run, receipt } = fixture(t);
    rmSync(join(run, "after", "front.png"));
    assert.match(invoke(receipt).systemMessage, /front\.png/);
});

test("reports missing measurements from an optional diagnostic", t => {
    const { run, receipt } = fixture(t);
    rmSync(join(run, "after", "sections.json"));
    assert.match(invoke(receipt).systemMessage, /sections\.json/);
});

test("verifies motion shot IDs and requires the held-out board", t => {
    const { run, receipt } = fixture(t, { motion: true });
    assert.match(invoke(receipt).hookSpecificOutput.additionalContext, /1 shots/);
    rmSync(join(run, "motion-holdout.png"));
    assert.match(invoke(receipt).systemMessage, /motion-holdout\.png/);
});

test("reports a manifest no longer matching the receipt", t => {
    const { manifest, data, receipt } = fixture(t);
    writeFileSync(manifest, data + "\n");
    assert.match(invoke(receipt).systemMessage, /manifest differs/);
});

test("a failed command cannot claim a previous run", t => {
    const { manifest } = fixture(t);
    assert.match(invoke("Output directory already exists: " + dirname(manifest)).systemMessage, /No completion receipt/);
});
