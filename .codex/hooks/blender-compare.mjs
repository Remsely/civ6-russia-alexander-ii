import { createHash } from "node:crypto";
import { readFileSync, realpathSync, statSync } from "node:fs";
import { dirname, isAbsolute, join, relative, sep } from "node:path";
import { fileURLToPath } from "node:url";

const receiptPrefix = "BLEND_COMPARE_RESULT ";

function isCompareCommand(command) {
    return command.split(/\r?\n/).some(line => {
        const tokens = line.trimStart().replace(/^&\s+/, "").match(/"[^"]*"|'[^']*'|[^\s]+/g) ?? [];
        const [executable, script, action] = tokens.slice(0, 3)
            .map(token => token.replace(/^["']|["']$/g, "").replaceAll("\\", "/"));
        return /(?:^|\/)python(?:3(?:\.\d+)?)?(?:\.exe)?$/i.test(executable)
            && /(?:^|\/)tools\/blend\.py$/i.test(script) && action === "compare";
    });
}

function outputText(response) {
    if (typeof response === "string") return response;
    if (Array.isArray(response)) return response.map(outputText).join("\n");
    return outputText(response?.output ?? response?.stdout ?? response?.text ?? response?.content ?? "");
}

function containedPath(root, path) {
    const actual = realpathSync(path);
    const fromRoot = relative(root, actual);
    if (!fromRoot || isAbsolute(fromRoot) || fromRoot === ".." || fromRoot.startsWith(".." + sep)) {
        throw new Error("A reported file is outside the expected directory.");
    }
    return actual;
}

function verifyFile(run, spec, name) {
    if (!spec || typeof spec.path !== "string" || !Number.isSafeInteger(spec.bytes)) {
        throw new Error(`Missing file entry for ${name}.`);
    }
    const path = containedPath(run, spec.path);
    const stat = statSync(path);
    if (path !== containedPath(run, join(run, name)) || !stat.isFile() || stat.size !== spec.bytes) {
        throw new Error(`Wrong path or size for ${name}.`);
    }
}

function verifyReceipt(root, receipt) {
    if (typeof receipt.manifest !== "string" || !isAbsolute(receipt.manifest)) {
        throw new Error("The comparison did not report an absolute manifest path.");
    }
    const path = containedPath(root, receipt.manifest);
    if (!path.endsWith(sep + "run.json")) throw new Error("Expected a run.json manifest.");
    const raw = readFileSync(path);
    if (createHash("sha256").update(raw).digest("hex") !== receipt.sha256) {
        throw new Error("The manifest differs from the file reported by this comparison.");
    }
    const report = JSON.parse(raw);
    const start = Date.parse(report.started_at);
    const end = Date.parse(report.completed_at);
    if (report.schema_version !== 1 || report.status !== "passed" ||
        !Number.isFinite(start) || !Number.isFinite(end) || start > end ||
        !Array.isArray(report.views) || report.views.length === 0 ||
        report.views.some(view => typeof view !== "string" || !/^[a-z-]+$/.test(view))) {
        throw new Error("The manifest does not describe a completed comparison.");
    }
    const run = dirname(path);
    verifyFile(run, report.comparison, "comparison.png");
    let frames = report.views;
    if (report.motion_shots) {
        if (!Array.isArray(report.motion_shots) || report.motion_shots.length === 0 ||
            report.motion_shots.some(shot => typeof shot?.id !== "string" || !/^[a-z0-9][a-z0-9-]*$/.test(shot.id))) {
            throw new Error("The manifest has an invalid motion schedule.");
        }
        frames = report.motion_shots.map(shot => shot.id);
        if (report.motion_shots.some(shot => shot.held_out)) {
            verifyFile(run, report.motion_holdout, "motion-holdout.png");
        }
    }
    if (report.guides) verifyFile(run, report.guides, "guides.png");
    if (report.surface_pins) verifyFile(run, report.surface_pins, "surface-pins.png");
    if (report.sections) verifyFile(run, report.sections, "sections.png");
    for (const side of ["before", "after"]) {
        const render = report.renders?.[side];
        verifyFile(run, render?.cameras, join(side, "cameras.json"));
        verifyFile(run, render?.render_report, join(side, "render.json"));
        if (report.surface_pins) verifyFile(run, render?.surface_pins, join(side, "surface-pins.json"));
        if (report.sections) verifyFile(run, render?.sections, join(side, "sections.json"));
        for (const frame of frames) {
            verifyFile(run, render?.images?.[frame], join(side, frame + ".png"));
        }
        for (const view of report.views) {
            if (report.guides) verifyFile(run, render?.guides?.[view], join(side, view + ".guides.json"));
        }
    }
    const coverage = report.motion_shots ? `${frames.length} shots` : `${report.views.length} views`;
    return `Blender comparison verified (${coverage}): ${path}`;
}

function review(payload, root) {
    const command = payload.tool_input?.command;
    if (payload.hook_event_name !== "PostToolUse" || payload.tool_name !== "Bash" ||
        typeof command !== "string" || !isCompareCommand(command)) return;
    const response = payload.tool_response;
    const exitCode = response?.exit_code ?? response?.exitCode;
    if (Number.isInteger(exitCode) && exitCode !== 0) {
        throw new Error("The comparison command exited with an error.");
    }
    const receipts = outputText(response).split(/\r?\n/).filter(line => line.startsWith(receiptPrefix));
    if (!receipts.length) {
        throw new Error("No completion receipt was returned by this command. Check the original tool output.");
    }
    return receipts.map(line => verifyReceipt(root, JSON.parse(line.slice(receiptPrefix.length)))).join("\n");
}

try {
    const payload = JSON.parse(readFileSync(0, "utf8"));
    const root = realpathSync(fileURLToPath(new URL("../..", import.meta.url)));
    const context = review(payload, root);
    if (context) console.log(JSON.stringify({
        hookSpecificOutput: { hookEventName: "PostToolUse", additionalContext: context },
    }));
} catch (error) {
    console.log(JSON.stringify({ systemMessage: `Blender comparison: ${error.message}` }));
}
