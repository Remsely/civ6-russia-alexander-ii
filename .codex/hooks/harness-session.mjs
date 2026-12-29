import { readFileSync, realpathSync, statSync } from "node:fs";
import { extname, isAbsolute, join, relative, sep } from "node:path";
import { fileURLToPath } from "node:url";

const statePath = "art/build/head-v250/harness-state.json";
const sources = new Set(["startup", "resume", "compact"]);

function invalid(field) {
    throw new Error(`проверьте поле ${field}`);
}

function text(value, field, limit) {
    if (typeof value !== "string" || !value.trim()) invalid(field);
    const line = value.trim().replace(/\s+/gu, " ");
    return line.length <= limit ? line : line.slice(0, limit - 1) + "…";
}

function frame(value, field) {
    if (!Number.isSafeInteger(value)) invalid(field);
    return value;
}

function inside(root, path) {
    const fromRoot = relative(root, path);
    return fromRoot !== "" && fromRoot !== ".." && !fromRoot.startsWith(".." + sep) && !isAbsolute(fromRoot);
}

function projectFile(root, value, field) {
    if (typeof value !== "string" || !value ||
        /[\\:\u0000-\u001f]/.test(value) ||
        value.split("/").some(part => !part || part === "." || part === "..")) {
        invalid(field);
    }
    let path;
    try {
        path = realpathSync(join(root, value));
        if (!inside(root, path) || !statSync(path).isFile()) invalid(field);
    } catch {
        invalid(field);
    }
    return value;
}

function readState(root) {
    let path;
    try {
        path = realpathSync(join(root, statePath));
    } catch (error) {
        if (error.code === "ENOENT") return;
        throw new Error("не удалось найти запись");
    }
    if (!inside(root, path) || !statSync(path).isFile()) {
        throw new Error("ожидался файл в рабочей копии");
    }
    try {
        return JSON.parse(readFileSync(path, "utf8").replace(/^\uFEFF/, ""));
    } catch {
        throw new Error("не удалось прочитать JSON");
    }
}

export function harnessSessionOutput(event, projectRoot) {
    if (event?.hook_event_name !== "SessionStart" || !sources.has(event.source)) return;
    try {
        const root = realpathSync(projectRoot);
        const state = readState(root);
        if (state === undefined || state?.status === "inactive") return;
        if (state?.schema_version !== 1 || state.status !== "active") invalid("schema_version/status");

        const scenePath = projectFile(root, state.scene?.path, "scene.path");
        if (extname(scenePath).toLowerCase() !== ".blend") invalid("scene.path");
        const scene = text(state.scene.name, "scene.name", 100);
        const sceneFrame = frame(state.scene.frame, "scene.frame");
        const report = projectFile(root, state.last_verified?.path, "last_verified.path");
        const verified = text(state.last_verified.label, "last_verified.label", 150);
        const next = text(state.next_test?.description, "next_test.description", 350);
        const view = text(state.next_test.view, "next_test.view", 100);
        const nextFrame = frame(state.next_test.frame, "next_test.frame");

        if (!Array.isArray(state.rejected)) invalid("rejected");
        const rejected = state.rejected.map((item, index) => text(item, `rejected[${index}]`, 130));
        if (state.evidence !== undefined && !Array.isArray(state.evidence)) invalid("evidence");
        const evidence = (state.evidence ?? []).map((item, index) => projectFile(root, item, `evidence[${index}]`));

        const lines = [
            `Локальная запись при продолжении 3D Harness · ${statePath}`,
            `Задача — ${text(state.task, "task", 180)}`,
            `Бриф — ${text(state.brief, "brief", 420)}`,
            `Сцена — ${scenePath} · ${scene} · кадр ${sceneFrame}`,
            `Последняя проверка — ${verified} · ${report}`,
            `Следующий тест — ${next} · ракурс ${view} · кадр ${nextFrame}`,
        ];
        if (rejected.length) lines.push(`Отклонено — ${rejected.slice(0, 3).join(" · ")}`);
        if (evidence.length) lines.push(`Артефакты — ${evidence.slice(0, 3).join(" · ")}`);
        return { hookSpecificOutput: { hookEventName: "SessionStart", additionalContext: lines.join("\n") } };
    } catch (error) {
        return { systemMessage: `Harness · ${statePath} · ${error.message}` };
    }
}

if (process.argv[1] && realpathSync(process.argv[1]) === realpathSync(fileURLToPath(import.meta.url))) {
    const input = JSON.parse(readFileSync(0, "utf8").replace(/^\uFEFF/, ""));
    const result = harnessSessionOutput(input, fileURLToPath(new URL("../..", import.meta.url)));
    if (result) console.log(JSON.stringify(result));
}
