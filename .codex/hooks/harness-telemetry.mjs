import { appendFileSync, lstatSync, mkdirSync, readFileSync, realpathSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

const trialPattern = /^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$/;
const journalDirectory = "art/build/head-v250/harness-trials/telemetry";
const maxJournalBytes = 1024 * 1024;
const statuses = new Set(["completed", "failed", "cancelled"]);
const usageFields = [
    "input_tokens",
    "cached_input_tokens",
    "cache_write_input_tokens",
    "output_tokens",
    "reasoning_output_tokens",
    "total_tokens",
];

function slug(value) {
    return typeof value === "string" && /^[A-Za-z0-9][A-Za-z0-9._/-]{0,127}$/.test(value) ? value : null;
}

function tokenUsage(usage) {
    const counts = {};
    for (const field of usageFields) {
        const count = usage?.[field];
        if (Number.isSafeInteger(count) && count >= 0) counts[field] = count;
    }
    return Object.keys(counts).length ? counts : null;
}

function localDirectory(projectRoot) {
    let path = realpathSync(projectRoot);
    for (const segment of journalDirectory.split("/")) {
        path = join(path, segment);
        try {
            mkdirSync(path);
        } catch (error) {
            if (error.code !== "EEXIST") throw error;
        }
        // lstat rejects junctions and symbolic directory links without following them.
        if (!lstatSync(path).isDirectory()) throw new Error("A journal directory is not local.");
    }
    return path;
}

export function recordModelRequest(projectRoot, trialId, event, now = new Date()) {
    if (typeof trialId !== "string" || !trialPattern.test(trialId) ||
        event?.hook_event_name !== "PostModelRequest" || !statuses.has(event.status)) return;

    const record = {
        schema_version: 1,
        trial: trialId,
        recorded_at: now.toISOString(),
        model: slug(event.model),
        role: slug(event.agent_type),
        status: event.status,
        token_usage: tokenUsage(event.token_usage),
    };
    const row = JSON.stringify(record) + "\n";
    const path = join(localDirectory(projectRoot), `trial-${trialId}.jsonl`);
    const existing = lstatSync(path, { throwIfNoEntry: false });
    if (existing && !existing.isFile()) throw new Error("The journal is not a regular file.");
    if ((existing?.size ?? 0) + Buffer.byteLength(row) > maxJournalBytes) {
        throw new Error("The journal reached its size limit.");
    }
    appendFileSync(path, row, { encoding: "utf8" });
}

if (process.argv[1] && realpathSync(process.argv[1]) === fileURLToPath(import.meta.url)) {
    const trialId = process.env.CIV6_HARNESS_TRIAL_ID;
    if (trialId && trialPattern.test(trialId)) {
        try {
            const event = JSON.parse(readFileSync(0, "utf8").replace(/^\uFEFF/, ""));
            recordModelRequest(fileURLToPath(new URL("../..", import.meta.url)), trialId, event);
        } catch {
            console.error("Harness telemetry could not record this attempt in the local journal.");
            process.exitCode = 1;
        }
    }
}
