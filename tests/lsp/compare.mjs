// Asks tsb and the reference the same questions about real files, and prints where the answers differ.
//   node tests/lsp/compare.mjs [--tsb PATH] [--ref PATH] [--only diagnostic,hover] [--diff [--width 600]] [--serial] FILE...
// --settings '{"js/ts": {...}}' has the user's settings by section, for servers that ask with workspace/configuration.
// --format '{"tabSize": 2, "insertSpaces": false}' has the options of the requests that format.
// Every file is opened in a directory of its own with a tsconfig.json, unless --root names a project that has it.
// --open names other files, with commas, that the client opens first, such as those of other projects.
// --locale is the client's language, which the setting "locale" overrides.
// --init '{"runExternalCode": true}' adds to the initialization options, here so that content mappers may run.
// --vs asks as Visual Studio does, which gets colored text besides the plain one.
// The reference answers questions side by side, and an answer can depend on what a checker was asked before. --serial waits for
// each answer before it asks again.
import { cpSync, mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { basename, join, resolve } from "node:path";
import { canonical, capabilities as clientCapabilities, Client, uriOf } from "./client.mjs";
import { compareAnswers, followUps, questions } from "./questions.mjs";

const options = { format: '{"tabSize": 4, "insertSpaces": true}', tsb: "build/tsb", ref: `${process.env.HOME}/ref/tsc/node_modules/.bin/tsc`, only: "", root: "", options: "{}", settings: "", init: "{}", locale: undefined, open: "", width: "600" };
const files = [];
let showDiff = false, serial = false, vs = false;
for (let i = 2; i < process.argv.length; i++) {
    const a = process.argv[i];
    if (a === "--diff") showDiff = true;
    else if (a === "--serial") serial = true;
    else if (a === "--vs") vs = true;
    else if (a.startsWith("--")) options[a.slice(2)] = process.argv[++i];
    else files.push(a);
}

const capabilities = vs ? { ...clientCapabilities, _vs_supportsVisualStudioExtensions: true } : clientCapabilities;

const table = questions(JSON.parse(options.format));
const wanted = name => options.only === "" || options.only.split(",").includes(name);

const initializationOptions = {
    ...JSON.parse(options.init),
    userPreferences: {
        includeInlayParameterNameHints: "all", includeInlayFunctionParameterTypeHints: true, includeInlayVariableTypeHints: true,
        includeInlayPropertyDeclarationTypeHints: true, includeInlayFunctionLikeReturnTypeHints: true, includeInlayEnumMemberValueHints: true,
    },
};

async function ask(server, root, file, text) {
    const client = server === "tsb" ? new Client(resolve(options.tsb), ["--lsp", "--stdio"], root) : new Client(options.ref, ["--lsp", "--stdio"], root);
    if (options.settings) client.settings = JSON.parse(options.settings);
    await client.initialize(root, options.settings
        ? { capabilities: { ...capabilities, workspace: { ...capabilities.workspace, configuration: true } }, initializationOptions: JSON.parse(options.init), locale: options.locale }
        : { capabilities, initializationOptions, locale: options.locale });
    for (const other of options.open.split(",").filter(Boolean)) client.open(resolve(other), readFileSync(other, "utf8"));
    client.open(file, text);
    const uri = uriOf(file);
    const answers = new Map();
    const pending = [];
    const add = (key, method, params) => {
        const request = () => client.request(method, params).then(a => answers.set(key, a));
        pending.push(serial && pending.length ? pending.at(-1).then(request) : request());
    };
    const label = (kind, { at, name }) => name === undefined ? kind : `${kind} ${at.line + 1}:${at.character + 1} ${JSON.stringify(name)}`;
    for (const [kind, [places, method, params]] of Object.entries(table)) {
        if (wanted(kind)) for (const place of places(text)) add(label(kind, place), method, { textDocument: { uri }, ...params(place.at, place.name, text, uri) });
    }
    await Promise.all(pending);
    // Then about what the server found itself.
    for (const [kind, [about, next]] of Object.entries(followUps)) {
        if (!wanted(kind)) continue;
        const [places, method, params] = table[about];
        for (const place of places(text)) {
            const { result } = answers.get(label(about, place)) ?? await client.request(method, { textDocument: { uri }, ...params(place.at, place.name, text, uri) });
            for (const [name, ...request] of next(result, uri)) answers.set(`${label(kind, place)} ${name}`, await client.request(...request));
        }
    }
    await client.close();
    return answers;
}

const totals = new Map();
for (const file of files) {
    let root = options.root, path = file;
    if (!root) {
        root = mkdtempSync(join(tmpdir(), "lsp-"));
        path = join(root, basename(file));
        cpSync(file, path);
        writeFileSync(join(root, "tsconfig.json"), JSON.stringify({ compilerOptions: { strict: true, target: "esnext", ...JSON.parse(options.options) }, files: [basename(file)] }));
    }
    const text = readFileSync(path, "utf8");
    const [ours, theirs] = [await ask("tsb", root, path, text), await ask("ref", root, path, text)];
    for (const [key, expected] of theirs) {
        const kind = key.split(" ")[0];
        const total = totals.get(kind) ?? { same: 0, reordered: 0, different: 0, crashed: 0 };
        totals.set(kind, total);
        const got = ours.get(key);
        const result = compareAnswers(kind, got, expected);
        if (result !== "different") { total[result]++; continue; }
        total.different++;
        if (/panic/.test(got?.error?.message ?? "")) total.crashed++;
        if (showDiff) console.log(`${basename(file)} ${key}\n  tsb: ${canonical(got)?.slice(0, +options.width)}\n  ref: ${canonical(expected).slice(0, +options.width)}`);
    }
}
for (const [kind, t] of totals) console.log(`${kind}: ${t.same} same, ${t.reordered ? `${t.reordered} in another order, ` : ""}${t.different} different${t.crashed ? `, ${t.crashed} of them crashes` : ""}`);
process.exitCode = [...totals.values()].some(t => t.different) ? 1 : 0;
