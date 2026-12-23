// Stops long requests, and checks what the client gets, how soon the server is free again, and that later answers are complete.
//   node tests/lsp/cancel.mjs [--tsb PATH] [--ref PATH]
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { canonical, capabilities, Client, uriOf } from "./client.mjs";

const options = { tsb: "build/tsb", ref: `${process.env.HOME}/ref/tsc/node_modules/.bin/tsc` };
for (let i = 2; i < process.argv.length; i += 2) options[process.argv[i].slice(2)] = process.argv[i + 1];

const root = mkdtempSync(join(tmpdir(), "cancel-"));
const big = join(root, "big.ts"), small = join(root, "small.ts");
const functions = Array.from({ length: 6000 }, (_, i) => `export function f${i}(a: { x: number; y: string }) {
    const b = { ...a, z: ${i}, shared };
    const c: { x: string } = b;
    return [b, c].map(d => d.x);
}
`);
const texts = { [big]: `import { shared } from "./small";\n${functions.join("")}`, [small]: "export const shared = 1;\nshared;\n" };
for (const [file, text] of Object.entries(texts)) writeFileSync(file, text);
writeFileSync(join(root, "tsconfig.json"), JSON.stringify({ compilerOptions: { strict: true, target: "esnext" }, files: ["big.ts", "small.ts"] }));

const hover = { textDocument: { uri: uriOf(small) }, position: { line: 1, character: 1 } };
const wait = ms => new Promise(done => setTimeout(done, ms));
const diagnostic = file => ["textDocument/diagnostic", { textDocument: { uri: uriOf(file) } }];
const references = ["textDocument/references", { ...hover, context: { includeDeclaration: true } }];
const cancel = (client, id) => client.notify("$/cancelRequest", { id });
const edit = client => client.notify("textDocument/didChange", { textDocument: { uri: uriOf(big), version: 2 }, contentChanges: [{ text: texts[big] + "f0;\n" }] });

let failed = false;
const check = (what, holds) => { if (!holds) { failed = true; console.log(`  WRONG: ${what}`); } };

async function start(command) {
    const client = new Client(command, ["--lsp", "--stdio"], root);
    await client.initialize(root, { capabilities });
    for (const [file, text] of Object.entries(texts)) client.open(file, text);
    await client.request("textDocument/hover", hover);
    return client;
}

for (const [server, command] of [["tsb", options.tsb], ["tsc", options.ref]]) {
    const fresh = await start(command);
    const began = performance.now();
    const whole = await fresh.request(...diagnostic(big));
    console.log(`${server}: diagnostics take ${Math.round(performance.now() - began)} ms`);
    const found = await fresh.request(...references);
    await fresh.close();
    for (const [title, request, stop, code] of [
        ["canceled diagnostics", diagnostic(big), cancel, -32800],
        ["outdated diagnostics", diagnostic(big), edit, server === "tsb" ? -32802 : undefined],
        ["canceled references", references, cancel, -32800],
    ]) {
        const client = await start(command);
        const id = client.next++, answer = client.request(...request, id);
        await wait(title.includes("references") ? 2 : 100);
        const stopped = performance.now();
        stop(client, id);
        const next = client.request("textDocument/hover", hover);
        const { error } = await answer;
        const answered = performance.now() - stopped;
        check(`the hover is ${canonical(await next)}`, (await next).result);
        console.log(`${server}: ${title}: ${error ? `error ${error.code}` : "an answer"} after ${Math.round(answered)} ms, the next answer after ${Math.round(performance.now() - stopped)} ms`);
        // A request can be done before it's canceled.
        if (error) check(`expected ${code}, not ${canonical(error)}`, error.code === code);
        const again = await client.request(...diagnostic(big));
        check("later diagnostics are complete", canonical(again) === canonical(whole));
        check("later references are complete", (await client.request(...references)).result.length === found.result.length);
        await client.close();
    }
}
rmSync(root, { recursive: true });
process.exit(failed ? 1 : 0);
