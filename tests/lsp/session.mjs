// Types a text into a file of a project, one character at a time, in tsb and in the reference, and asks after each change what an
// editor asks. Prints where the answers differ, how long they took, and how much memory each server holds.
//   node tests/lsp/session.mjs --tsb PATH --root PROJECT --file FILE --text TEXT [--rounds N] [--every N] [--rename LINE:COLUMN]
// The text goes at the end of the file. Each round types it, deletes it at once, closes the file and opens it again.
import { readdirSync, readFileSync } from "node:fs";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";
import { canonical, capabilities, Client } from "./client.mjs";

const options = { tsb: "build/tsb", ref: `${process.env.HOME}/ref/tsc/node_modules/.bin/tsc`, root: ".", rounds: "1", every: "1", text: "", file: "", rename: "" };
for (let i = 2; i < process.argv.length; i += 2) options[process.argv[i].slice(2)] = process.argv[i + 1];
const root = resolve(options.root), file = resolve(root, options.file), uri = pathToFileURL(file).href;
const original = readFileSync(file, "utf8").replace(/\n?$/, "\n");
const typed = options.text.replaceAll("\\n", "\n");

/** Megabytes that the server and the processes it started hold. */
function memory(pid) {
    let total = 0;
    const parents = new Map();
    for (const p of readdirSync("/proc").filter(p => /^\d+$/.test(p))) {
        try { parents.set(+p, +/^PPid:\s*(\d+)/m.exec(readFileSync(`/proc/${p}/status`, "utf8"))[1]); } catch {}
    }
    for (const p of parents.keys()) {
        let at = p;
        while (at && at !== pid) at = parents.get(at);
        if (at !== pid) continue;
        try { total += +/^VmRSS:\s*(\d+)/m.exec(readFileSync(`/proc/${p}/status`, "utf8"))?.[1] || 0; } catch {}
    }
    return Math.round(total / 1024);
}

/** The names that only the reference completes, by importing them. tsb doesn't plan to, and has a keyword of that name instead. */
const imported = answer => new Set((answer.result?.items ?? []).filter(i => i.data?.autoImport).map(i => i.label));

function without(answer, names) {
    if (names.size > 0 && answer.result?.items) answer.result.items = answer.result.items.filter(i => !names.has(i.label));
    return canonical(answer);
}

function end(text) {
    const lines = text.split("\n");
    return { line: lines.length - 1, character: lines.at(-1).length };
}

async function session(command) {
    const client = new Client(resolve(command), ["--lsp", "--stdio"], root);
    await client.initialize(root, { capabilities });
    const answers = [], times = [], sizes = [];
    let version = 1;
    const ask = async (label, kind, method, params) => {
        const start = performance.now();
        const answer = await client.request(method, { textDocument: { uri }, ...params });
        times.push({ kind, label, ms: performance.now() - start });
        answers.push({ kind, label, answer });
    };
    for (let round = 0; round < +options.rounds; round++) {
        client.open(file, original);
        await ask(`round ${round} open`, "first diagnostic", "textDocument/diagnostic", {});
        let text = original;
        for (let i = 0; i < typed.length; i++) {
            const at = end(text);
            text += typed[i];
            client.notify("textDocument/didChange", { textDocument: { uri, version: ++version }, contentChanges: [{ range: { start: at, end: at }, text: typed[i] }] });
            if (i % +options.every !== 0 && i !== typed.length - 1) continue;
            const position = end(text), label = `round ${round} after ${JSON.stringify(typed.slice(0, i + 1).slice(-30))}`;
            await ask(label, "diagnostic", "textDocument/diagnostic", {});
            await ask(label, "completion", "textDocument/completion", { position });
            await ask(label, "hover", "textDocument/hover", { position });
            await ask(label, "signatureHelp", "textDocument/signatureHelp", { position });
            await ask(label, "documentHighlight", "textDocument/documentHighlight", { position });
            await ask(label, "semanticTokens", "textDocument/semanticTokens/full", {});
            await ask(label, "inlayHint", "textDocument/inlayHint", { range: { start: { line: Math.max(0, position.line - 60), character: 0 }, end: position } });
        }
        if (options.rename) {
            const [line, character] = options.rename.split(":").map(n => +n - 1);
            await ask(`round ${round}`, "references", "textDocument/references", { position: { line, character }, context: { includeDeclaration: true } });
            await ask(`round ${round}`, "rename", "textDocument/rename", { position: { line, character }, newName: "renamed" });
        }
        client.notify("textDocument/didChange", { textDocument: { uri, version: ++version }, contentChanges: [{ range: { start: end(original), end: end(text) }, text: "" }] });
        await ask(`round ${round} undone`, "diagnostic", "textDocument/diagnostic", {});
        sizes.push(memory(client.process.pid));
        client.notify("textDocument/didClose", { textDocument: { uri } });
    }
    await client.close();
    return { answers, times, sizes, stderr: client.stderr };
}

const ours = await session(options.tsb), theirs = await session(options.ref);
const same = new Map(), shown = new Map();
ours.answers.forEach((ours, i) => {
    const { kind, label } = ours;
    const count = same.get(kind) ?? { same: 0, different: 0 };
    same.set(kind, count);
    const other = theirs.answers[i].answer, names = imported(other);
    const got = without(ours.answer, names), expected = without(other, names);
    if (got === expected) { count.same++; return; }
    count.different++;
    if ((shown.get(kind) ?? 0) >= 3) return;
    shown.set(kind, (shown.get(kind) ?? 0) + 1);
    let from = 0;
    while (got[from] === expected[from]) from++;
    from = Math.max(0, from - 80);
    console.log(`${kind} ${label}\n  tsb: ${got.slice(from, from + 300)}\n  ref: ${expected.slice(from, from + 300)}`);
});
for (const { kind, label, answer } of theirs.answers) {
    if (kind === "rename" || kind === "references") console.log(`${kind} ${label}: ${canonical(answer).split(kind === "rename" ? '"newText"' : '"uri"').length - 1} places`);
}
const figures = (times, kind) => {
    const ms = times.filter(t => t.kind === kind).map(t => t.ms).sort((a, b) => a - b);
    return `${ms[ms.length >> 1].toFixed(0)}/${ms.at(-1).toFixed(0)} ms, ${ms.filter(t => t > 100).length} over 100 ms`;
};
for (const [kind, c] of same) console.log(`${kind}: ${c.same} same, ${c.different} different; median/worst tsb ${figures(ours.times, kind)}; ref ${figures(theirs.times, kind)}`);
// The first answer after a crash waits for a new process, so it says nothing about its own request.
const slow = ours.times.filter((t, i) => t.ms > 100 && !/diagnostic/.test(t.kind) && !ours.answers[i - 1]?.answer.error);
for (const t of slow.slice(0, 5)) console.log(`slow: ${t.kind} ${t.label} ${t.ms.toFixed(0)} ms`);
console.log(`memory after each round: tsb ${ours.sizes.join(" ")} MB; ref ${theirs.sizes.join(" ")} MB`);
if (ours.stderr) console.log(`tsb wrote: ${ours.stderr.slice(0, 600)}`);
