// Measures how long tsb and the reference take to answer an editor, and prints a table with the median and the slowest of each question.
//   node tests/lsp/latency.mjs [--tsb PATH] [--ref PATH] [--seed 1] [--files 8] [--each 5] [--only errors,hover] [--slow 3] PROJECT...
// PROJECT is a directory with a tsconfig.json. Nothing is written to it. One server runs at a time, and both get the same questions, one
// after the other. The table says how many answers differ, because a wrong answer can be a fast one.
//   errors       the errors of a file, from the moment a new line is sent
//   members      the completions after a dot, from the moment that text is sent
//   names        the completions after the first letters of a name on a new line, also from then on. They take about ten times as long as
//                members, because every name that can be imported is among them, so one median of both would say nothing
//   hover, definition, references     of a name, while nothing changes
// --files is how many files are open, and --each how many questions of a kind each of them gets. --slow lists the slowest questions, and
// those where tsb is behind the most.
// Effect's 72 projects only find each other when its packages are installed, which our copy leaves out. To measure that, copy the
// directory without its node_modules and .git, and there run
//   CI=1 pnpm install --frozen-lockfile --ignore-scripts --ignore-pnpmfile     (17 s, 2.7 GB)
// Then give it the copy's packages/effect. The first search loads all projects and takes 10 s, in tsc 5 s.
import { readdirSync, readFileSync } from "node:fs";
import { basename, dirname, join, relative, resolve } from "node:path";
import { canonical, capabilities, Client, uriOf } from "./client.mjs";
import { compareAnswers, linesOf } from "./questions.mjs";
import { random } from "./random_steps.mjs";

const options = { tsb: "build/tsb", ref: `${process.env.HOME}/ref/tsc/node_modules/@typescript/typescript-linux-x64/lib/tsc`, seed: "1", files: "8", each: "5", only: "", slow: "0" };
const projects = [];
for (let i = 2; i < process.argv.length; i++) {
    if (process.argv[i].startsWith("--")) options[process.argv[i].slice(2)] = process.argv[++i];
    else projects.push(resolve(process.argv[i].replace(/^~/, process.env.HOME)));
}
const KINDS = ["errors", "members", "names", "hover", "definition", "references"].filter(k => !options.only || options.only.split(",").includes(k));

function scripts(directory, out = []) {
    for (const entry of readdirSync(directory, { withFileTypes: true })) {
        if (entry.name === "node_modules" || entry.name.startsWith(".") || entry.name === "dist" || entry.name === "build") continue;
        const path = join(directory, entry.name);
        if (entry.isDirectory()) scripts(path, out);
        else if (/(?<!\.d)\.tsx?$/.test(entry.name)) out.push(path);
    }
    return out;
}

/** The questions about a project: `{ kind, file, text, method, position }`. With a text, that is what the file has from then on. */
function choose(root) {
    const r = random(+options.seed), all = scripts(root).sort(), files = [], out = [];
    while (files.length < Math.min(+options.files, all.length)) {
        const file = r.pick(all), text = readFileSync(file, "utf8");
        if (!files.some(f => f.file === file) && text.length > 1500 && text.length < 400000) files.push({ file, text });
        else all.splice(all.indexOf(file), 1);
    }
    /** Names in code, as far as a scan by lines can tell. */
    const places = text => linesOf(text).flatMap((line, i) => /^\s*(\/\/|\*|\/\*)/.test(line) ? [] : [...line.replace(/(["'`]).*?\1/g, s => " ".repeat(s.length)).matchAll(/[A-Za-z_$][\w$]*/g)]
        .filter(m => !/^(import|export|const|let|var|function|return|type|interface|from|if|else|for|new|extends|class|as|await|async|this|typeof|keyof|in|of)$/.test(m[0])).map(m => ({ line: i, character: m.index, name: m[0] })));
    const starts = text => linesOf(text).flatMap((line, i) => /^(export|const|let|function|type|interface|class|describe|test|it)\b/.test(line) ? [i] : []);
    const withLine = (text, line, added) => { const lines = text.split("\n"); lines.splice(line, 0, added); return lines.join("\n"); };
    for (let n = 0; n < +options.each; n++) for (const { file, text } of files) {
        const names = places(text), lines = starts(text), dots = names.filter(p => linesOf(text)[p.line][p.character - 1] === ".");
        if (!names.length) continue;
        const line = lines.length ? r.pick(lines) : 0, position = ({ line, character }) => ({ line, character });
        out.push({ kind: "errors", file, text: withLine(text, line, `const zz${n} = ${n};`), method: "textDocument/diagnostic" });
        if (dots.length && n % 2 === 0) {
            const at = r.pick(dots), rows = text.split("\n");
            rows[at.line] = rows[at.line].slice(0, at.character) + rows[at.line].slice(at.character + at.name.length);
            out.push({ kind: "members", file, text: rows.join("\n"), method: "textDocument/completion", position: position(at) });
        } else {
            const start = r.pick(names).name.slice(0, 2);
            out.push({ kind: "names", file, text: withLine(text, line, start), method: "textDocument/completion", position: { line, character: start.length } });
        }
        // Back to the text on disk, which the other questions are about.
        out.push({ kind: "back", file, text, method: "textDocument/hover", position: position(names[0]) });
        for (const kind of ["hover", "definition", "references"]) out.push({ kind, file, method: `textDocument/${kind}`, position: position(r.pick(names)) });
    }
    return { files, questions: out.filter(q => q.kind === "back" || KINDS.includes(q.kind)) };
}

async function ask(command, root, { files, questions }) {
    const client = new Client(resolve(command), ["--lsp", "--stdio"], root), answers = [];
    await client.initialize(root, { capabilities, initializationOptions: { userPreferences: { disableAutomaticTypeAcquisition: true } } });
    const begun = performance.now();
    for (const { file, text } of files) client.open(file, text);
    await client.request("textDocument/diagnostic", { textDocument: { uri: uriOf(files[0].file) } });
    const opened = performance.now() - begun;
    for (const { file } of files.slice(1)) await client.request("textDocument/diagnostic", { textDocument: { uri: uriOf(file) } });
    let version = 1;
    for (const { file, text, method, position } of questions) {
        const uri = uriOf(file), start = performance.now();
        if (text !== undefined) client.notify("textDocument/didChange", { textDocument: { uri, version: ++version }, contentChanges: [{ text }] });
        const answer = await client.request(method, { textDocument: { uri }, position, context: method.endsWith("references") ? { includeDeclaration: true } : undefined });
        answers.push({ answer, ms: performance.now() - start });
    }
    await client.close();
    return { opened, answers };
}

const number = ms => ms < 10 ? ms.toFixed(1) : ms.toFixed(0);
const summary = list => { const all = list.toSorted((a, b) => a - b); return [all[all.length >> 1], all.at(-1)]; };
console.log("| project | question | tsb: median | slowest | tsc: median | slowest | answers | different |\n|---|---|---:|---:|---:|---:|---:|---:|");
const behind = [];
for (const root of projects) {
    const plan = choose(root);
    // The first server to start would be the only one to read the files from disk.
    await ask(options.ref, root, { ...plan, questions: [] });
    const ours = await ask(options.tsb, root, plan), theirs = await ask(options.ref, root, plan);
    const name = basename(root) === "src" ? basename(dirname(root)) : basename(root);
    console.log(`| ${name} | first errors | ${number(ours.opened)} | | ${number(theirs.opened)} | | 1 | |`);
    for (const kind of KINDS) {
        const rows = plan.questions.flatMap((q, i) => q.kind === kind ? [{ ...q, got: ours.answers[i], want: theirs.answers[i] }] : []);
        const different = rows.filter(q => compareAnswers(q.method.slice("textDocument/".length), q.got.answer, q.want.answer) === "different");
        const [a, b] = [summary(rows.map(q => q.got.ms)), summary(rows.map(q => q.want.ms))];
        console.log(`| ${name} | ${kind} | ${number(a[0])} | ${number(a[1])} | ${number(b[0])} | ${number(b[1])} | ${rows.length} | ${different.length} |`);
        const say = (why, q) => {
            const { line, character } = q.position ?? { line: 0, character: 0 }, result = q.want.answer.result, list = result?.items ?? result;
            behind.push(`${why}: ${name} ${kind} ${relative(root, q.file)}:${line + 1}:${character + 1}, tsb ${number(q.got.ms)}, tsc ${number(q.want.ms)} ms, ${Array.isArray(list) ? list.length : canonical(result)?.length} in the answer`);
        };
        for (const q of rows.toSorted((x, y) => y.got.ms - x.got.ms).slice(0, +options.slow)) say("slowest", q);
        for (const q of rows.toSorted((x, y) => (y.got.ms - y.want.ms) - (x.got.ms - x.want.ms)).slice(0, +options.slow)) say("behind", q);
        for (const q of different.slice(0, +options.slow)) say("different", q);
    }
}
if (behind.length) console.log("\n" + behind.join("\n"));
