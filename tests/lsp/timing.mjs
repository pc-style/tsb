// Checks the answers to an editor that doesn't wait: one that edits and opens files while searches in several projects run, one that asks
// for more while a search needs all processes, and one that opens a new file before the file system tells of it. Also ends processes.
//   node tests/lsp/timing.mjs [--tsb PATH]
import { spawnSync } from "node:child_process";
import { mkdirSync, mkdtempSync, readFileSync, rmSync, symlinkSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { capabilities, Client, uriOf } from "./client.mjs";

const tsb = resolve(process.argv[2] === "--tsb" ? process.argv[3] : "build/tsb");
const root = mkdtempSync(join(tmpdir(), "moving-"));
// Each project refers to the one before. `b` has the file that is open, and the search in `b` leads to `c` and `d`.
const texts = { a: "export const one = 1;\none;\n" };
for (const [name, before] of [["b", "a"], ["c", "b"], ["d", "c"]]) texts[name] = `export { one } from "../${before}/main";\nimport { one } from "../${before}/main";\none;\n`;
writeFileSync(join(root, "tsconfig.json"), JSON.stringify({ files: [], references: Object.keys(texts).map(path => ({ path })) }));
for (const [name, text] of Object.entries(texts)) {
    mkdirSync(join(root, name));
    writeFileSync(join(root, name, "main.ts"), text);
    writeFileSync(join(root, name, "tsconfig.json"), JSON.stringify({
        compilerOptions: { composite: true, outDir: "out" }, files: ["main.ts"], references: name === "a" ? [] : [{ path: `../${String.fromCharCode(name.charCodeAt(0) - 1)}` }],
    }));
}
const file = name => join(root, name, "main.ts");
const uris = Object.fromEntries(Object.keys(texts).map(name => [uriOf(file(name)), name]));

let failed = 0;
const check = (what, holds) => { if (!holds) { failed++; console.log(`WRONG: ${what}`); } };

async function start(...open) {
    const client = new Client(tsb, ["--lsp", "--stdio"], root);
    await client.initialize(root, { capabilities });
    for (const name of open) client.open(file(name), texts[name]);
    return client;
}
/** Asks for the references of the `one` at the end of a project's file, which has got `added` more lines. */
const ask = (client, name, added, id = client.next++) => client.request("textDocument/references", {
    textDocument: { uri: uriOf(file(name)) }, position: { line: texts[name].split("\n").length - 2 + added, character: 1 }, context: { includeDeclaration: true },
}, id);
const addLine = (client, name, version) => client.notify("textDocument/didChange", {
    textDocument: { uri: uriOf(file(name)), version }, contentChanges: [{ range: { start: { line: 0, character: 0 }, end: { line: 0, character: 0 } }, text: "//\n" }],
});
/** The places, as `b:3:1`, with the lines that edits added to each file taken away. */
const places = ({ result }, added = {}) => result?.map(l => `${uris[l.uri]}:${l.range.start.line + 1 - (added[uris[l.uri]] ?? 0)}:${l.range.start.character + 1}`).sort().join(" ") ?? "no answer";

// Each edit adds a line at the top of a file, so an answer that mixes two texts, or one for a text that the client didn't have when it
// asked, is on the wrong lines or misses places.
const alone = await start("b");
const right = places(await ask(alone, "b", 0));
await alone.close();
check(`the search leads to all projects: ${right}`, ["a", "b", "c", "d"].every(name => right.includes(`${name}:`)));

for (let round = 0; round < 5; round++) {
    // The file of the request, and one that only other projects ask about.
    const client = await start("b", "d"), added = { b: 0, d: 0 }, answers = [];
    for (let i = 1; i <= 12; i++) {
        const now = { ...added }, what = `answer ${i} of round ${round}`;
        answers.push(ask(client, "b", added.b).then(a => check(`${what} is ${places(a, now)}, not ${right}`, places(a, now) === right)));
        const name = i % 3 ? "b" : "d";
        addLine(client, name, i + 1);
        added[name]++;
    }
    await Promise.all(answers);
    await client.close();
}

// A request that is canceled while it waits behind an edit gets no other answer, and the ones after it do.
const client = await start("b");
const first = ask(client, "b", 0);
addLine(client, "b", 2);
const second = client.next++, canceled = ask(client, "b", 1, second), last = ask(client, "b", 1);
client.notify("$/cancelRequest", { id: second });
check("the first answer is for the first text", places(await first) === right);
const { error } = await canceled;
check(`the canceled request says ${JSON.stringify(error)}`, error?.code === -32800);
check("the answer after it is for the second text", places(await last, { b: 1 }) === right);
await client.close();

// The process of a project ends while it has nothing to do. The server learns that when it writes to it.
const survivor = await start("b");
await ask(survivor, "b", 0);
for (let round = 0; round < 10; round++) {
    spawnSync("pkill", ["-KILL", "-P", survivor.process.pid]);
    await Promise.race([ask(survivor, "b", 0), survivor.exited]);
}
// A search fails when the server hasn't heard yet that one of its processes is gone.
let after;
for (let i = 0; i < 5 && !after?.result && !survivor.exit; i++) after = await Promise.race([ask(survivor, "b", 0), survivor.exited]);
check("the server goes on without a project's process", !survivor.exit && places(after) === right);
if (!survivor.exit) await survivor.close();

const processes = ({ process: { pid } }) => readFileSync(`/proc/${pid}/task/${pid}/children`, "utf8").trim().split(" ").filter(Boolean).map(Number);
/** Waits for a process of the server that isn't among `known`, without a pause, so that it has only just begun. */
const newProcess = (client, known) => { for (const end = Date.now() + 5000; Date.now() < end; ) { const found = processes(client).find(p => !known.includes(p)); if (found) return found; } };

// It ends while the server asks it whether it has the file that was just opened. Without the file's own project, a search would leave out
// places and not say so, and so would all later ones. `children` says at once when the process is there.
for (let round = 0; round < 5; round++) {
    const asker = await start("b"), child = newProcess(asker, []);
    if (child) process.kill(child, "SIGKILL");
    for (let i = 0; i < 2; i++) {
        const answer = await ask(asker, "b", 0);
        check(`search ${i} after a process ended early finds ${places(answer)}, not ${right}`, child && (answer.error || places(answer) === right));
    }
    await asker.close();
}

// Two searches fail because one project's process ends twice. Then the other processes end, which have the second search still to do, and
// an edit and a third search after it. The new processes must take in the edit once.
for (let round = 0; round < 3; round++) {
    const asker = await start("b");
    await ask(asker, "b", 0);
    const old = processes(asker);
    for (const p of old) process.kill(p, "SIGSTOP");
    const failing = [ask(asker, "b", 0), ask(asker, "b", 0)];
    addLine(asker, "b", 2);
    const last = ask(asker, "b", 1);
    // The server refuses this at once. By then it has passed on the first search.
    await asker.request("tsb/unknown", {});
    process.kill(old[0], "SIGKILL");
    check("the first search fails with its process", (await failing[0]).error);
    process.kill(newProcess(asker, old), "SIGKILL");
    check("the second search fails with its process", (await failing[1]).error);
    for (const p of old.slice(1)) process.kill(p, "SIGKILL");
    for (const [what, answer] of [["third", await last], ["fourth", await ask(asker, "b", 1)]]) {
        check(`the ${what} search is ${places(answer, { b: 1 })}, not ${right}`, places(answer, { b: 1 }) === right);
    }
    await asker.close();
}

// The first file comes along with the end of the start. The server asks to watch files before it looks for the project of that file, as the
// client doesn't tell of what changes on the disk until then.
const watcher = new Client(tsb, ["--lsp", "--stdio"], root), unknown = 100;
await watcher.request("initialize", { rootUri: uriOf(root), capabilities: { ...capabilities, workspace: { didChangeWatchedFiles: { dynamicRegistration: true } } } });
const isAsked = new Promise(done => watcher.waiting.set(unknown, { resolve: () => done(JSON.stringify(watcher.requests).includes("workspace/didChangeWatchedFiles")) }));
watcher.raw([
    { method: "initialized", params: {} },
    { method: "textDocument/didOpen", params: { textDocument: { uri: uriOf(file("b")), languageId: "typescript", version: 1, text: texts.b } } },
    // The server refuses this at once.
    { id: unknown, method: "tsb/unknown", params: {} },
].map(m => JSON.stringify({ jsonrpc: "2.0", ...m })).map(body => `Content-Length: ${body.length}\r\n\r\n${body}`).join(""));
check("the server asks to watch files before it looks for a project", await isAsked);
await watcher.close();

// An import has looked for the folder of the new file.
const creator = await start(), errors = async () => (await creator.request("textDocument/diagnostic", { textDocument: { uri: uriOf(file("b")) } })).result?.items.map(d => d.code).join();
creator.open(file("b"), `import { two } from "./new/two";\nexport const one: string = two;\n`);
check("the import leads nowhere at first", await errors() === "2307");
mkdirSync(join(root, "b/new"));
writeFileSync(join(root, "b/new/two.ts"), "export const two = 2;\n");
creator.open(join(root, "b/new/two.ts"), "export const two = 2;\n");
const now = await errors();
// The file is in the program now, but not in the list of its config file.
check(`the import leads to the new file: ${now}, not 6307,2322`, now === "6307,2322");
await creator.close();

// The client tells of new files, but not of their new folders. A project without references keeps what only packages had a say in, and a
// folder that wasn't there isn't one of them: for a file in it, for a name with a slash at the end, and for types.
const unreferenced = join(root, "unreferenced"), user = join(unreferenced, "main.ts"), userText = `import { two } from "./new/two";\nimport { three } from "./other/";\ntwo; three; four;\n`;
mkdirSync(unreferenced);
writeFileSync(join(unreferenced, "tsconfig.json"), JSON.stringify({ compilerOptions: { module: "esnext", moduleResolution: "bundler", typeRoots: ["types"], types: ["four"] }, files: ["main.ts"] }));
writeFileSync(user, userText);
const teller = await start(), codes = async () => (await teller.request("textDocument/diagnostic", { textDocument: { uri: uriOf(user) } })).result?.items.map(d => d.code).join();
teller.open(user, userText);
check("the folders are missing at first", await codes() === "2307,2307,2304");
const come = { "new/two.ts": "export const two = 2;\n", "other/index.ts": "export const three = 3;\n", "types/four/index.d.ts": "declare const four: number;\n" };
for (const [name, text] of Object.entries(come)) {
    mkdirSync(join(unreferenced, name, ".."), { recursive: true });
    writeFileSync(join(unreferenced, name), text);
    teller.notify("workspace/didChangeWatchedFiles", { changes: [{ uri: uriOf(join(unreferenced, name)), type: 1 }] });
    const left = await codes(), wanted = { "new/two.ts": "2307,2304", "other/index.ts": "2304", "types/four/index.d.ts": "" }[name];
    check(`${name} is found in its new folder: ${left}, not ${wanted}`, left === wanted);
}
await teller.close();

// A folder of a repository is open by itself, and its config file extends one above it. Visual Studio Code only tells of a file outside the
// workspace when a pattern with a base there asks for it.
const subfolder = join(root, "subfolder");
mkdirSync(subfolder);
writeFileSync(join(root, "shared.json"), "{}");
writeFileSync(join(subfolder, "tsconfig.json"), JSON.stringify({ extends: "../shared.json", files: ["main.ts"] }));
writeFileSync(join(subfolder, "main.ts"), texts.a);
const lone = new Client(tsb, ["--lsp", "--stdio"], subfolder);
await lone.initialize(subfolder, { capabilities: { ...capabilities, workspace: { didChangeWatchedFiles: { dynamicRegistration: true, relativePatternSupport: true } } } });
lone.open(join(subfolder, "main.ts"), texts.a);
await lone.request("textDocument/diagnostic", { textDocument: { uri: uriOf(join(subfolder, "main.ts")) } });
const patterns = () => lone.requests.filter(r => r.method === "client/registerCapability").flatMap(r => r.params.registrations).flatMap(r => r.registerOptions.watchers ?? []).map(w => w.globPattern);
const isShared = p => p.baseUri === uriOf(root) && p.pattern === "shared.json";
for (const end = Date.now() + 5000; !patterns().some(isShared) && Date.now() < end;) await new Promise(done => setTimeout(done, 10));
check(`the server asks to watch the config file above the workspace: ${JSON.stringify(patterns())}`, patterns().some(isShared));
await lone.close();

// Its own config file doesn't include the file any more, and two loaded projects import it. The solution names the older one first.
const homes = join(root, "homes"), inHomes = name => join(homes, name, "main.ts");
const home = (name, text, ...references) => {
    mkdirSync(join(homes, name), { recursive: true });
    writeFileSync(inHomes(name), text);
    const config = { compilerOptions: { composite: true, rootDir: ".", outDir: "out" }, include: ["*.ts"], references: references.map(path => ({ path: `../${path}` })) };
    writeFileSync(join(homes, name, "tsconfig.json"), JSON.stringify(config));
};
home("core", "export { one } from './inner';\n");
writeFileSync(join(homes, "core/inner.ts"), "export const one = 1;\n");
home("lib", "import { one } from '../core/main';\nexport const two = one;\n", "core");
home("app", "import { two } from '../lib/main';\ntwo;\n", "lib");
// Any file may belong to this project, which doesn't list all that it imports. So the search for the project of the file below loads it.
home("tool", "");
writeFileSync(join(homes, "tool/tsconfig.json"), "{}");
writeFileSync(join(homes, "loose.ts"), "export {};\n");
writeFileSync(join(homes, "tsconfig.json"), JSON.stringify({ files: [], references: ["core", "lib", "app", "tool"].map(path => ({ path })) }));
const mover = await start(), core = { textDocument: { uri: uriOf(inHomes("core")) } };
mover.open(join(homes, "loose.ts"), "export {};\n");
for (const name of ["lib", "core"]) mover.open(inHomes(name), readFileSync(inHomes(name), "utf8"));
await mover.request("textDocument/hover", { ...core, position: { line: 0, character: 9 } });
const loaded = processes(mover);
mover.notify("workspace/didChangeWatchedFiles", { changes: [{ uri: uriOf(join(homes, "lib/tsconfig.json")), type: 2 }] });
await mover.request("textDocument/hover", { ...core, position: { line: 0, character: 9 } });
check("a config file elsewhere doesn't have the project of a loose file looked for", processes(mover).join() === loaded.join());
await mover.request("textDocument/references", { textDocument: { uri: uriOf(inHomes("lib")) }, position: { line: 1, character: 13 }, context: { includeDeclaration: true } });
writeFileSync(join(homes, "core/tsconfig.json"), JSON.stringify({ compilerOptions: { composite: true }, files: [] }));
mover.notify("workspace/didChangeWatchedFiles", { changes: [{ uri: uriOf(join(homes, "core/tsconfig.json")), type: 2 }] });
const moved = (await mover.request("textDocument/diagnostic", core)).result?.items.find(d => d.code === 6059)?.message;
check(`the file goes to lib, and its import is outside of that: ${moved}`, moved?.includes(`'rootDir' '${join(homes, "lib")}'`));
await mover.close();

// No project has `loose.ts`, so the one above was loaded to look for it, and a search goes there, too. Once another file is opened, that project
// is let go. A change of the config file has `loose.ts` looked for again, but that doesn't bring the project back.
const above = join(root, "above"), below = { "main.ts": texts.a, "loose.ts": "export {};\n", "second.ts": "export {};\n" };
mkdirSync(join(above, "inner"), { recursive: true });
writeFileSync(join(above, "user.ts"), "import { one } from './inner/main';\none;\n");
writeFileSync(join(above, "tsconfig.json"), JSON.stringify({ files: ["user.ts"] }));
writeFileSync(join(above, "inner/tsconfig.json"), JSON.stringify({ files: ["main.ts", "second.ts"] }));
for (const [name, text] of Object.entries(below)) writeFileSync(join(above, "inner", name), text);
const opener = await start(), uses = async () => (await opener.request("textDocument/references", {
    textDocument: { uri: uriOf(join(above, "inner/main.ts")) }, position: { line: 1, character: 1 }, context: { includeDeclaration: true } })).result?.length;
for (const [name, wanted] of [["main.ts", 2], ["loose.ts", 4], ["second.ts", 2]]) {
    if (name === "second.ts") opener.notify("workspace/didChangeWatchedFiles", { changes: [{ uri: uriOf(join(above, "inner/tsconfig.json")), type: 2 }] });
    opener.open(join(above, "inner", name), below[name]);
    const found = await uses();
    check(`after ${name} was opened, the search finds ${found} places, not ${wanted}`, found === wanted);
}
await opener.close();

// A search in more projects than run at once ends the process of the open file. Requests for that file need it again meanwhile.
const many = join(root, "many"), names = Array.from({ length: 60 }, (_, i) => `user${i}`);
const add = (name, text, config) => { mkdirSync(join(many, name), { recursive: true }); writeFileSync(join(many, name, "main.ts"), text); writeFileSync(join(many, name, "tsconfig.json"), JSON.stringify(config)); };
const composite = { composite: true, outDir: "out" };
add("base", texts.a, { compilerOptions: composite, files: ["main.ts"] });
// Long enough that all processes are at work when a request comes.
const functions = Array.from({ length: 10000 }, (_, i) => `export function f${i}(a: { x: number }) { return [a, { x: ${i} }].map(b => b.x); }\n`).join("");
for (const name of names) add(name, `import { one } from "../base/main";\none;\n${functions}`, { compilerOptions: composite, files: ["main.ts"], references: [{ path: "../base" }] });
writeFileSync(join(many, "tsconfig.json"), JSON.stringify({ files: [], references: ["base", ...names].map(path => ({ path })) }));
const wait = ms => new Promise(done => setTimeout(() => done("no answer"), ms));
const base = join(many, "base/main.ts"), at = { textDocument: { uri: uriOf(base) }, position: { line: 1, character: 1 } };
for (let round = 0; round < 3; round++) {
    const asker = await start(), hovers = [];
    asker.open(base, texts.a);
    let found;
    const search = asker.request("textDocument/references", { ...at, context: { includeDeclaration: true } }).then(a => found = a);
    for (const end = Date.now() + 20000; !found && Date.now() < end; await wait(3)) hovers.push(asker.request("textDocument/hover", at));
    check(`the search finds ${found?.result?.length} places, not ${2 + 2 * names.length}`, found?.result?.length === 2 + 2 * names.length);
    const answers = await Promise.race([Promise.all(hovers), wait(10000)]);
    check(`all ${hovers.length} requests during the search are answered`, answers !== "no answer" && answers.every(a => a.result));
    asker.process.kill("SIGKILL");
}

// All processes belong to open files that nobody has asked anything about, and the search needs some of them for other projects.
const collector = await start();
for (const name of ["base", ...names.slice(0, 14)]) collector.open(join(many, name, "main.ts"), readFileSync(join(many, name, "main.ts"), "utf8"));
const all = await Promise.race([collector.request("textDocument/references", { ...at, context: { includeDeclaration: true } }), wait(20000)]);
check(`the search beside many open files finds ${all.result?.length} places, not ${2 + 2 * names.length}`, all.result?.length === 2 + 2 * names.length);
collector.process.kill("SIGKILL");

// What the user types while such a search runs is taken in at once, and doesn't get into the answer. Most projects are asked long after the edits.
const late = join(many, "user29/main.ts"), lateText = readFileSync(late, "utf8"), other = join(many, "user28/main.ts");
const comment = (asker, file, version) => asker.notify("textDocument/didChange", {
    textDocument: { uri: uriOf(file), version }, contentChanges: [{ range: { start: { line: 0, character: 0 }, end: { line: 0, character: 0 } }, text: "//\n" }],
});
const hover = (asker, file, line) => asker.request("textDocument/hover", { textDocument: { uri: uriOf(file) }, position: { line, character: 1 } });
const sorted = a => JSON.stringify(a?.result?.map(l => `${l.uri} ${l.range.start.line}`).sort());
let expected;
for (const [what, pause, cancels] of [["at once", 0], ["later", 300], ["after a cancel", 300, true]]) {
    const asker = await start();
    asker.open(base, texts.a);
    asker.open(late, lateText);
    await Promise.all([hover(asker, base, 1), hover(asker, late, 1)]);
    let isDone = false;
    const id = asker.next++, begun = Date.now();
    const answer = asker.request("textDocument/references", { ...at, context: { includeDeclaration: true } }, id).then(a => { isDone = true; return a; });
    await wait(pause);
    if (cancels) asker.notify("$/cancelRequest", { id });
    // The names are on their lines only in the text of the edit just before.
    const edited = Date.now(), seen = [];
    for (let i = 1; i <= 4; i++) {
        for (const file of [base, late]) comment(asker, file, i + 1);
        seen.push(hover(asker, base, 1 + i), hover(asker, late, 1 + i));
    }
    check(`edits ${what} are taken in one by one`, (await Promise.all(seen)).every(a => a.result));
    const waited = Date.now() - edited;
    if (!cancels) check(`edits ${what} don't wait for the search`, !isDone);
    // A file that is opened meanwhile.
    asker.open(other, `//\n//\n//\n${readFileSync(other, "utf8")}`);
    check(`a file that is opened ${what} has its text`, (await hover(asker, other, 4)).result);
    const found = await answer, took = Date.now() - begun;
    if (cancels) check("the canceled search says so", found.error?.code === -32800);
    else {
        expected ??= sorted({ result: [0, 1].map(line => ({ uri: uriOf(base), range: { start: { line: line, character: 0 } } })).concat(
            names.flatMap(name => [0, 1].map(line => ({ uri: uriOf(join(many, name, "main.ts")), range: { start: { line } } })))) });
        check(`the search with edits ${what} is for the text before them`, sorted(found) === expected);
    }
    console.log(`edits ${what}: ${waited} ms, search: ${took} ms`);
    // All have the new text now.
    const again = await asker.request("textDocument/references", { ...at, position: { line: 5, character: 1 }, context: { includeDeclaration: true } });
    const moved = l => l.uri === uriOf(base) || l.uri === uriOf(late) ? 4 : l.uri === uriOf(other) ? 3 : 0;
    const back = { result: again.result?.map(l => ({ uri: l.uri, range: { start: { line: l.range.start.line - moved(l) } } })) };
    check(`the search after edits ${what} is for the text after them`, sorted(back) === expected);
    asker.process.kill("SIGKILL");
}

// The server reads the config file before it starts the project's process. From 32 directories on one level, reading can use more threads,
// which that process wouldn't have.
const wide = join(root, "wide"), inWide = i => join(wide, `src/part${i}/main.ts`);
for (let i = 0; i < 40; i++) {
    mkdirSync(join(inWide(i), ".."), { recursive: true });
    writeFileSync(inWide(i), `export const part: string = ${i};\n`);
}
writeFileSync(join(wide, "tsconfig.json"), JSON.stringify({ include: ["src"] }));
const reader = await start();
reader.open(inWide(3), readFileSync(inWide(3), "utf8"));
const wideErrors = await Promise.race([reader.request("textDocument/diagnostic", { textDocument: { uri: uriOf(inWide(3)) } }), wait(10000)]);
check("a project with many directories answers", wideErrors.result?.items.map(d => d.code).join() === "2322");
reader.process.kill("SIGKILL");

// When a file comes or goes on disk, only what is known of it is forgotten. Those who import it must notice, also through a link, even that of a
// package, and also when a file with the same name is somewhere else.
const disk = join(root, "disk"), main = join(disk, "main.ts"), mainText = 'import "./one";\nimport "./link/two";\nimport "./other/one";\nimport "./later/three";\nimport "linked/four";\nimport "linked/new/five";\n';
for (const name of ["real", "other", "node_modules"]) mkdirSync(join(disk, name), { recursive: true });
for (const name of ["link", "node_modules/linked"]) symlinkSync(join(disk, "real"), join(disk, name));
for (const name of ["main.ts", "one.ts", "other/one.ts", "real/two.ts"]) writeFileSync(join(disk, name), name === "main.ts" ? mainText : "export {};\n");
writeFileSync(join(disk, "tsconfig.json"), JSON.stringify({ include: ["*.ts", "real", "other", "later"] }));
const diskClient = await start();
diskClient.open(main, mainText);
const missing = async () => (await diskClient.request("textDocument/diagnostic", { textDocument: { uri: uriOf(main) } })).result?.items.map(d => d.range.start.line).join();
check(`the last three imports are missing, not ${await missing()}`, await missing() === "3,4,5");
for (const [changes, wanted] of [
    [["-one.ts"], "0,3,4,5"], [["+one.ts"], "3,4,5"], [["-real/two.ts"], "1,3,4,5"], [["+real/two.ts"], "3,4,5"], [["+real/four.ts"], "3,5"],
    [["-real/four.ts"], "3,4,5"], [["+later/three.ts"], "4,5"], [["+real/new/five.ts"], "4"], [["-other/one.ts", "+real/four.ts"], "2"],
    [["-one.ts", "+other/one.ts", "+real/new.ts"], "0"], [["+one.ts", "-real/new.ts"], ""], [["-one.ts", "+one.ts"], ""], [["-later/three.ts"], "3"],
]) {
    for (const change of changes) {
        const path = join(disk, change.slice(1));
        if (change[0] === "-") rmSync(path);
        else { mkdirSync(join(path, ".."), { recursive: true }); writeFileSync(path, "export {};\n"); }
    }
    diskClient.notify("workspace/didChangeWatchedFiles", { changes: changes.map(c => ({ uri: uriOf(join(disk, c.slice(1))), type: c[0] === "-" ? 3 : 1 })) });
    const found = await missing();
    check(`after ${changes.join(" ")} the imports on lines ${found} are missing, not ${wanted}`, found === wanted);
}
diskClient.process.kill("SIGKILL");

// The implementations of a module are its imports. One search finds them all, so they take about as long as its references, not 1500 times.
const imported = join(root, "imported"), importer = `import { one } from "./main";\none;\n${"// no import\n".repeat(200)}`;
mkdirSync(imported);
writeFileSync(join(imported, "main.ts"), texts.a);
for (let i = 0; i < 1500; i++) writeFileSync(join(imported, `user${i}.ts`), importer);
writeFileSync(join(imported, "tsconfig.json"), JSON.stringify({ include: ["*"] }));
const seeker = await start(), onModule = { textDocument: { uri: uriOf(join(imported, "user0.ts")) }, position: { line: 0, character: 24 } };
seeker.open(join(imported, "user0.ts"), importer);
await seeker.request("textDocument/hover", onModule);
const timed = async (method, params) => {
    const begun = performance.now(), { result } = await seeker.request(method, params);
    return { count: result?.length, ms: performance.now() - begun };
};
const references = await timed("textDocument/references", { ...onModule, context: { includeDeclaration: true } });
const implementations = await timed("textDocument/implementation", onModule);
console.log(`references of a module: ${references.ms.toFixed()} ms, implementations: ${implementations.ms.toFixed()} ms`);
check(`the module has ${references.count} references and ${implementations.count} implementations`, implementations.count >= 1500);
check("implementations of a module take one search", implementations.ms < 20 * references.ms + 100);
seeker.process.kill("SIGKILL");

rmSync(root, { recursive: true });
console.log(failed ? `${failed} wrong` : "all right");
process.exit(failed ? 1 : 0);
