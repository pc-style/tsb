// Edits files of a project in the middle, in tsb and in the reference, and compares the answers after each edit. An edit is one of:
// type (more text in the same file), other (in another file), both (in two files at once), import (a new import), undo.
//   node tests/lsp/edits.mjs TSB ROOT SEED COUNT FILE...
// AGAINST=fresh compares the server with one that is started again after each edit. TSB can then be the reference itself.
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";
import { canonical, capabilities, Client } from "./client.mjs";
const [tsb, rootArg, seedArg, countArg, ...names] = process.argv.slice(2);
const root = resolve(rootArg), files = names.map(n => resolve(root, n));
function rng(seed) { let s = +seed + 1; return n => { s = (Math.imul(s, 1103515245) + 12345) >>> 0; return (s >>> 8) % n; }; }
const snippets = ["const zz1 = 1;\n", "type ZZ<T> = T | string | { a: T };\n", "// note\n", "export const zz2 = (x: string | number) => ({ x, y: [x] });\n",
    "function zz3<T extends object>(a: T, ...b: (keyof T)[]) { return b; }\n", "let zz4: number = 'no';\n", "zz5.\n", "class ZZ6 { p = 1; #q = 'a'; }\n", "interface ZZ7 { a?: 1 }\n", "}\n"];
async function session(command, fresh = false) {
    const r = rng(seedArg);
    const start = async () => { const c = new Client(resolve(command), ["--lsp", "--stdio"], root); await c.initialize(root, { capabilities }); return c; };
    let client = await start();
    const texts = files.map(f => readFileSync(f, "utf8")), originals = [...texts], versions = files.map(() => 1), answers = [];
    files.forEach((f, i) => client.open(f, texts[i]));
    const uris = files.map(f => pathToFileURL(f).href);
    const ask = async (kind, label, f, method, params) => {
        const start = performance.now();
        const answer = await client.request(method, { textDocument: { uri: uris[f] }, ...params });
        answers.push({ kind, label: `${label} ${method} ${names[f]}`, answer, ms: performance.now() - start, method });
    };
    const change = (f, line, text, removed = 0) => {
        const lines = texts[f].split("\n"), added = text.split("\n").slice(0, -1);
        lines.splice(line, removed, ...added);
        texts[f] = lines.join("\n");
        client.notify("textDocument/didChange", { textDocument: { uri: uris[f], version: ++versions[f] }, contentChanges: [{ range: { start: { line, character: 0 }, end: { line: line + removed, character: 0 } }, text }] });
    };
    /** A line that starts a statement, so that most edits leave the file whole. */
    const place = f => { const l = texts[f].split("\n"); const s = l.flatMap((t, i) => /^(export|const|let|function|type|interface|class|test|describe)\b/.test(t) ? [i] : []); return s.length ? s[r(s.length)] : 0; };
    const word = f => { const l = texts[f].split("\n"); for (;;) { const line = r(l.length), m = [...l[line].matchAll(/[A-Za-z_]\w+/g)]; if (m.length) return { line, character: m[r(m.length)].index + 1 }; } };
    for (let f = 0; f < files.length; f++) await ask("open", "open", f, "textDocument/diagnostic", {});
    let f = 0;
    for (let n = 0; n < +countArg; n++) {
        const kind = ["type", "type", "type", "undo", "other", "import", "both"][r(7)];
        if (kind === "other") f = (f + 1) % files.length;
        const line = kind === "import" ? 0 : place(f);
        if (kind === "undo") {
            const l = texts[f].split("\n"); change(f, 0, originals[f].endsWith("\n") ? originals[f] : originals[f] + "\n", l.length - 1);
        } else change(f, line, kind === "import" ? `import * as zzi${n} from "./${["util", "nothing", "index"][r(3)]}.js";\n` : snippets[r(snippets.length)]);
        if (kind === "both") { const g = (f + 1) % files.length; change(g, place(g), snippets[r(snippets.length)]); }
        const label = `#${n} ${kind} line ${line + 1}`;
        if (fresh) { await client.close(); client = await start(); files.forEach((f, i) => client.open(f, texts[i])); }
        // Needs the new program and no checker, so its time is that of the reload.
        await ask(kind, label, f, "textDocument/documentSymbol", {});
        await ask("after", label, f, "textDocument/diagnostic", {});
        for (let g = 0; g < files.length; g++) if (g !== f) await ask("after", label, g, "textDocument/diagnostic", {});
        for (let i = 0; i < 3; i++) await ask("after", label, f, "textDocument/hover", { position: word(f) });
        await ask("after", label, f, "textDocument/references", { position: word(f), context: { includeDeclaration: true } });
        await ask("after", label, f, "textDocument/completion", { position: word(f) });
    }
    await client.close();
    return { answers, stderr: client.stderr };
}
const fresh = process.env.AGAINST === "fresh";
const ours = await session(tsb), theirs = await session(fresh ? tsb : `${process.env.HOME}/ref/tsc/node_modules/.bin/tsc`, fresh);
const count = {}; let shown = 0;
ours.answers.forEach((o, i) => {
    const t = theirs.answers[i], c = count[o.method] ??= { same: 0, different: 0 };
    const auto = new Set((t.answer.result?.items ?? []).filter(x => x.data?.autoImport).map(x => x.label));
    for (const a of [o.answer, t.answer]) if (auto.size && a.result?.items) a.result.items = a.result.items.filter(x => !auto.has(x.label));
    const got = canonical(o.answer), want = canonical(t.answer);
    if (got === want) { c.same++; return; }
    c.different++;
    if (shown++ >= 4) return;
    let at = 0; while (got[at] === want[at]) at++; at = Math.max(0, at - 100);
    console.log(`${o.label}\n  tsb: ${got.slice(at, at + 260)}\n  ref: ${want.slice(at, at + 260)}`);
});
for (const [k, c] of Object.entries(count)) console.log(`${k}: ${c.same} same, ${c.different} different`);
const med = (a, k) => { const m = a.filter(x => x.kind === k).map(x => x.ms).sort((x, y) => x - y); return m.length ? `${m[m.length >> 1].toFixed(1)} (${m.at(-1).toFixed(0)})` : "-"; };
for (const k of ["type", "undo", "other", "import", "both"]) console.log(`reload after ${k}: median (worst) tsb ${med(ours.answers, k)}, ref ${med(theirs.answers, k)} ms; ${ours.answers.filter(x => x.kind === k).length}`);
if (ours.stderr) console.log(`tsb wrote: ${ours.stderr.slice(0, 400)}`);
