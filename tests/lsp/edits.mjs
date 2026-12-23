// Edits files of a project in the middle, in tsb and in the reference, and compares the answers after each edit. An edit is one of:
// type (more text in the same file), other (in another file), both (in two files at once), undo, import (a new import), change (an
// import leads elsewhere), remove (an import), create (a file that didn't exist, and an import of it), late (the same, but the import
// comes first), gone (the last new file is closed). KINDS=import,change chooses among them.
// The new files exist only in the editor. Nothing is written to the project.
//   node tests/lsp/edits.mjs TSB ROOT SEED COUNT FILE...
// Once a file is created, the reference lists the files of the project in the order of a Go map, and its answers can depend on that.
// So the edits run in REFS sessions of it (3). An answer is the same when one of them gave it. When they disagree and none did, it is
// undecided, or reordered if it has the same places or completions as one of them.
// AGAINST=fresh compares the server with one that is started again after each edit. TSB can then be the reference itself.
import { readdirSync, readFileSync } from "node:fs";
import { basename, dirname, resolve } from "node:path";
import { canonical, capabilities, Client, uriOf } from "./client.mjs";
const [tsb, rootArg, seedArg, countArg, ...names] = process.argv.slice(2);
const root = resolve(rootArg), files = names.map(n => resolve(root, n));
function rng(seed) { let s = +seed + 1; return n => { s = (Math.imul(s, 1103515245) + 12345) >>> 0; return (s >>> 8) % n; }; }
/** The modules that an import in each file can name: those beside it, packages that may be there, and one that leads nowhere. */
const modules = files.map(f => [...readdirSync(dirname(f)).filter(n => /(?<!\.d)\.ts$/.test(n) && n !== basename(f)).map(n => `./${n.replace(/ts$/, "js")}`), "./nothing.js", "typescript", "node:fs"]);
const snippets = ["const zz1 = 1;\n", "type ZZ<T> = T | string | { a: T };\n", "// note\n", "export const zz2 = (x: string | number) => ({ x, y: [x] });\n",
    "function zz3<T extends object>(a: T, ...b: (keyof T)[]) { return b; }\n", "let zz4: number = 'no';\n", "zz5.\n", "class ZZ6 { p = 1; #q = 'a'; }\n", "interface ZZ7 { a?: 1 }\n", "}\n"];
const kinds = process.env.KINDS?.split(",") ?? ["type", "type", "type", "undo", "other", "both", "import", "import", "change", "change", "remove", "remove", "create", "late", "gone"];
async function session(command, fresh = false) {
    const r = rng(seedArg);
    const start = async () => { const c = new Client(resolve(command), ["--lsp", "--stdio"], root); await c.initialize(root, { capabilities }); return c; };
    let client = await start();
    const texts = files.map(f => readFileSync(f, "utf8")), originals = [...texts], versions = files.map(() => 1), answers = [], extra = [];
    files.forEach((f, i) => client.open(f, texts[i]));
    const uris = files.map(f => uriOf(f));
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
    const imports = f => texts[f].split("\n").flatMap((t, i) => /^(import|export)\b.*\bfrom "[^"]+";?$/.test(t) ? [i] : []);
    const pick = f => modules[f][r(modules[f].length)];
    for (let f = 0; f < files.length; f++) await ask("open", "open", f, "textDocument/diagnostic", {});
    let f = 0;
    for (let n = 0; n < +countArg; n++) {
        const kind = kinds[r(kinds.length)];
        if (kind === "other") f = (f + 1) % files.length;
        const known = imports(f), created = `zzfile${n}`;
        const line = ["import", "create", "late"].includes(kind) ? 0 : (kind === "change" || kind === "remove") && known.length ? known[r(known.length)] : place(f);
        if (kind === "undo") {
            const l = texts[f].split("\n"); change(f, 0, originals[f].endsWith("\n") ? originals[f] : originals[f] + "\n", l.length - 1);
        } else if (kind === "import") change(f, line, `import * as zzi${n} from "${pick(f)}";\n`);
        else if (kind === "change" && known.length) change(f, line, texts[f].split("\n")[line].replace(/"[^"]+"(;?)$/, `"${pick(f)}"$1`) + "\n", 1);
        else if (kind === "remove" && known.length) change(f, line, "", 1);
        else if (kind === "create" || kind === "late") {
            const path = resolve(dirname(files[f]), `${created}.ts`), text = `import { made${n}, type Made${n} } from "./${created}.js";\n`;
            extra.push([path, `import * as other from "${pick(f)}";\nexport const made${n} = other;\nexport interface Made${n} { a: string }\n`]);
            if (kind === "late") {
                change(f, line, text);
                await ask("after", `#${n} before late`, f, "textDocument/diagnostic", {});
            }
            client.open(...extra.at(-1));
            if (kind === "create") change(f, line, text);
        } else if (kind === "gone" && extra.length) {
            client.notify("textDocument/didClose", { textDocument: { uri: uriOf(extra.pop()[0]) } });
        } else change(f, line, snippets[r(snippets.length)]);
        if (kind === "both") { const g = (f + 1) % files.length; change(g, place(g), snippets[r(snippets.length)]); }
        const label = `#${n} ${kind} line ${line + 1}`;
        if (fresh) { await client.close(); client = await start(); files.forEach((f, i) => client.open(f, texts[i])); extra.forEach(e => client.open(...e)); }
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
const ours = await session(tsb), theirs = [];
for (let i = 0; i < (fresh ? 1 : +(process.env.REFS ?? 3)); i++) theirs.push(await session(fresh ? tsb : `${process.env.HOME}/ref/tsc/node_modules/.bin/tsc`, fresh));
const count = {}; let shown = 0;
/** Without the names that only the reference completes, by importing them. */
const plain = (answer, auto) => canonical(auto.size && answer.result?.items ? { ...answer, result: { ...answer.result, items: answer.result.items.filter(x => !auto.has(x.label)) } } : answer);
ours.answers.forEach((o, i) => {
    const c = count[o.method] ??= { same: 0, reordered: 0, different: 0, undecided: 0 };
    const pairs = theirs.map(t => {
        const answer = t.answers[i].answer, auto = new Set((answer.result?.items ?? []).filter(x => x.data?.autoImport).map(x => x.label));
        return [plain(o.answer, auto), plain(answer, auto)];
    });
    if (pairs.some(([got, want]) => got === want)) { c.same++; return; }
    const [got, want] = pairs[0], places = t => { const { result: a } = JSON.parse(t), list = a?.items ?? a; return Array.isArray(list) ? list.map(x => JSON.stringify(x)).sort().join() : t; };
    const result = pairs.every(p => p[1] === want) ? "different" : pairs.some(p => places(p[0]) === places(p[1])) ? "reordered" : "undecided";
    c[result]++;
    if (result === "reordered") return;
    if (shown++ >= 4) return;
    let at = 0; while (got[at] === want[at]) at++; at = Math.max(0, at - 100);
    console.log(`${result}: ${o.label}\n  tsb: ${got.slice(at, at + 260)}\n  ref: ${want.slice(at, at + 260)}`);
});
for (const [k, c] of Object.entries(count)) console.log(`${k}: ${c.same} same, ${c.reordered} reordered, ${c.different} different, ${c.undecided} undecided`);
const med = (a, k) => { const m = a.filter(x => x.kind === k).map(x => x.ms).sort((x, y) => x - y); return m.length ? `${m[m.length >> 1].toFixed(1)} (${m.at(-1).toFixed(0)})` : "-"; };
for (const k of new Set(kinds)) console.log(`reload after ${k}: median (worst) tsb ${med(ours.answers, k)}, ref ${med(theirs[0].answers, k)} ms; ${ours.answers.filter(x => x.kind === k).length}`);
if (ours.stderr) console.log(`tsb wrote: ${ours.stderr.slice(0, +(process.env.STDERR ?? 400))}`);
