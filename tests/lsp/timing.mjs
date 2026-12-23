// Checks the answers to an editor that doesn't wait: one that edits files while searches in several projects run, one that asks for more
// while a search needs all processes, and one that opens a new file before the file system tells of it.
//   node tests/lsp/timing.mjs [--tsb PATH]
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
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

// A search in more projects than run at once ends the process of the open file. Requests for that file need it again meanwhile.
const many = join(root, "many"), names = Array.from({ length: 30 }, (_, i) => `user${i}`);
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

rmSync(root, { recursive: true });
console.log(failed ? `${failed} wrong` : "all right");
process.exit(failed ? 1 : 0);
