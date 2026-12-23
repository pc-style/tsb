// Asks tsb and the reference the same questions about real files, and prints where the answers differ.
//   node tests/lsp/compare.mjs [--tsb PATH] [--ref PATH] [--only diagnostic,hover] [--diff [--width 600]] [--serial] FILE...
// --settings '{"js/ts": {...}}' has the user's settings by section, for servers that ask with workspace/configuration.
// --format '{"tabSize": 2, "insertSpaces": false}' has the options of the requests that format.
// Every file is opened in a directory of its own with a tsconfig.json, unless --root names a project that has it.
// --locale is the client's language, which the setting "locale" overrides.
// --vs asks as Visual Studio does, which gets colored text besides the plain one.
// The reference answers questions side by side, and an answer can depend on what a checker was asked before. --serial waits for
// each answer before it asks again.
import { cpSync, mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { basename, join, resolve } from "node:path";
import { canonical, capabilities as clientCapabilities, Client, uriOf } from "./client.mjs";

const options = { format: '{"tabSize": 4, "insertSpaces": true}', tsb: "build/tsb", ref: `${process.env.HOME}/ref/tsc/node_modules/.bin/tsc`, only: "", root: "", options: "{}", settings: "", locale: undefined, width: "600" };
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

const position = p => ({ position: p });
/** What to ask at each identifier. */
const atIdentifiers = {
    hover: ["textDocument/hover", position],
    hoverExpanded: ["textDocument/hover", p => ({ position: p, verbosityLevel: 1 })],
    definition: ["textDocument/definition", position],
    typeDefinition: ["textDocument/typeDefinition", position],
    sourceDefinition: ["custom/textDocument/sourceDefinition", position],
    implementation: ["textDocument/implementation", position],
    references: ["textDocument/references", p => ({ position: p, context: { includeDeclaration: true } })],
    referencesOnly: ["textDocument/references", p => ({ position: p, context: { includeDeclaration: false } })],
    groupedReferences: ["textDocument/_vs_references", p => ({ position: p, context: { includeDeclaration: true } })],
    documentHighlight: ["textDocument/documentHighlight", position],
    linkedEditingRange: ["textDocument/linkedEditingRange", position],
    prepareCallHierarchy: ["textDocument/prepareCallHierarchy", position],
    prepareRename: ["textDocument/prepareRename", position],
    rename: ["textDocument/rename", p => ({ position: p, newName: "renamed" })],
    renameQuoted: ["textDocument/rename", p => ({ position: p, newName: "not a \"name\"" })],
    signatureHelp: ["textDocument/signatureHelp", position],
    completion: ["textDocument/completion", position],
    selectionRange: ["textDocument/selectionRange", p => ({ positions: [p] })],
    workspaceSymbol: ["workspace/symbol", (_, name) => ({ query: name })],
    semanticTokensRange: ["textDocument/semanticTokens/range", p => ({ range: { start: p, end: { line: p.line + 2, character: 0 } } })],
};
/** What to ask where an argument may start or end: after each `(`, `,` and `<`, and at each `)`. */
const atArguments = {
    signatureHelp: ["textDocument/signatureHelp", position],
};
const formattingOptions = JSON.parse(options.format);
/** What to ask after each character that formats what comes before it: `{`, `}`, `;` and a line break. */
const atTyped = {
    onTypeFormatting: ["textDocument/onTypeFormatting", (p, ch) => ({ position: p, ch, options: formattingOptions })],
};
/** What to ask at the start of each line, about the two lines from there and about the middle of the line. */
const atLines = {
    rangeFormatting: ["textDocument/rangeFormatting", p => ({ range: { start: p, end: { line: p.line + 2, character: 0 } }, options: formattingOptions })],
    rangeFormattingInside: ["textDocument/rangeFormatting", (p, line) => ({
        range: { start: { line: p.line, character: Math.floor(line.length / 3) }, end: { line: p.line, character: Math.ceil(line.length * 2 / 3) } }, options: formattingOptions,
    })],
};
/** What to ask once per file. */
const atFiles = {
    formatting: ["textDocument/formatting", () => ({ options: formattingOptions })],
    diagnostic: ["textDocument/diagnostic", () => ({})],
    documentSymbol: ["textDocument/documentSymbol", () => ({})],
    codeLens: ["textDocument/codeLens", () => ({})],
    inlayHint: ["textDocument/inlayHint", text => ({ range: { start: { line: 0, character: 0 }, end: { line: text.split(/\r\n|\r|\n/).length, character: 0 } } })],
    foldingRange: ["textDocument/foldingRange", () => ({})],
    semanticTokens: ["textDocument/semanticTokens/full", () => ({})],
};
const wanted = name => options.only === "" || options.only.split(",").includes(name);

/** The positions of the names in a text, by a scan that also finds words in comments, where both servers should be silent. */
function names(text) {
    const out = [];
    text.split(/\r\n|\r|\n/).forEach((line, i) => {
        for (const m of line.matchAll(/[\p{L}_$][\p{L}\p{N}_$]*/gu)) out.push({ at: { line: i, character: m.index }, name: m[0] });
    });
    return out;
}

const argumentEdges = text => text.split(/\r\n|\r|\n/).flatMap((line, i) => [...line.matchAll(/[(,<)]/g)]
    .map(m => ({ at: { line: i, character: m.index + (m[0] === ")" ? 0 : 1) }, name: m[0] })));

const typed = text => text.split(/\r\n|\r|\n/).flatMap((line, i, lines) => [
    ...[...line.matchAll(/[{};]/g)].map(m => ({ at: { line: i, character: m.index + 1 }, name: m[0] })),
    ...i + 1 < lines.length ? [{ at: { line: i + 1, character: 0 }, name: "\n" }] : [],
]);
const lineStarts = text => text.split(/\r\n|\r|\n/).map((line, i) => ({ at: { line: i, character: 0 }, name: line }));

const initializationOptions = {
    userPreferences: {
        includeInlayParameterNameHints: "all", includeInlayFunctionParameterTypeHints: true, includeInlayVariableTypeHints: true,
        includeInlayPropertyDeclarationTypeHints: true, includeInlayFunctionLikeReturnTypeHints: true, includeInlayEnumMemberValueHints: true,
    },
};

/** The reference's answer without the completions that tsb leaves out: auto-imports. */
function supported(kind, answer) {
    if (kind !== "completion" || !answer?.result?.items) return answer;
    const items = answer.result.items.filter(i => !i.data?.autoImport);
    // The reference gives paths in no fixed order: files (17), directories (19) and modules (9).
    if (items.every(i => [17, 19, 9].includes(i.kind))) items.sort((a, b) => a.label < b.label ? -1 : a.label > b.label ? 1 : 0);
    return { result: items.length ? { ...answer.result, items } : null };
}

/** Calls in an order of their own: the reference has none for those whose first places are the same. */
function inOrder(answer) {
    if (!answer.result) return answer;
    return { result: answer.result.map(call => [canonical(call), call]).sort(([a], [b]) => a < b ? -1 : 1).map(([, call]) => call) };
}

/** The errors that tsb has fixes for: a missing type annotation with `isolatedDeclarations`. */
const fixed = code => code >= 9005 && code <= 9039;

async function ask(server, root, file, text) {
    const client = server === "tsb" ? new Client(resolve(options.tsb), ["--lsp", "--stdio"], root) : new Client(options.ref, ["--lsp", "--stdio"], root);
    if (options.settings) client.settings = JSON.parse(options.settings);
    await client.initialize(root, options.settings
        ? { capabilities: { ...capabilities, workspace: { ...capabilities.workspace, configuration: true } }, locale: options.locale }
        : { capabilities, initializationOptions, locale: options.locale });
    client.open(file, text);
    const uri = uriOf(file);
    const answers = new Map();
    const pending = [];
    const add = (key, method, params) => {
        const request = () => client.request(method, { textDocument: { uri }, ...params }).then(a => answers.set(key, a));
        pending.push(serial && pending.length ? pending.at(-1).then(request) : request());
    };
    for (const [name, [method, params]] of Object.entries(atFiles)) if (wanted(name)) add(name, method, params(text));
    for (const [places, questions] of [[names(text), atIdentifiers], [argumentEdges(text), atArguments], [typed(text), atTyped], [lineStarts(text), atLines]]) {
        for (const { at, name } of places) {
            for (const [kind, [method, params]] of Object.entries(questions)) {
                if (wanted(kind)) add(`${kind} ${at.line + 1}:${at.character + 1} ${JSON.stringify(name)}`, method, params(at, name));
            }
        }
    }
    await Promise.all(pending);
    if (wanted("completionDetails")) {
        // Of three completions at each name.
        for (const { at, name } of names(text)) {
            const list = supported("completion", await client.request("textDocument/completion", { textDocument: { uri }, position: at }));
            const items = list.result?.items ?? [];
            for (const item of new Set([items[0], items[Math.floor(items.length / 2)], items.at(-1)])) {
                if (item) answers.set(`completionDetails ${at.line + 1}:${at.character + 1} ${name} ${item.label}`, await client.request("completionItem/resolve", item));
            }
        }
    }
    // Of what the servers found themselves: who calls each function, what it calls, and what each lens counts.
    for (const [key, { result }] of [...answers]) {
        if (key.startsWith("prepareCallHierarchy")) {
            for (const item of result ?? []) {
                for (const calls of ["incomingCalls", "outgoingCalls"]) {
                    if (wanted(calls)) answers.set(`${calls} ${key.split(" ").slice(1).join(" ")} ${item.name}`, inOrder(await client.request(`callHierarchy/${calls}`, { item })));
                }
            }
        }
        if (key === "codeLens" && wanted("codeLensResolve")) {
            for (const lens of result ?? []) {
                const { line, character } = lens.range.start;
                answers.set(`codeLensResolve ${line + 1}:${character + 1} ${lens.data.kind}`, await client.request("codeLens/resolve", lens));
            }
        }
    }
    if (wanted("codeAction") || wanted("fixAll")) {
        const { result } = await client.request("textDocument/diagnostic", { textDocument: { uri } });
        const fixable = (result?.items ?? []).filter(d => fixed(d.code));
        const actions = (range, context) => client.request("textDocument/codeAction", { textDocument: { uri }, range, context });
        for (const d of wanted("codeAction") ? fixable : []) {
            const at = `${d.range.start.line + 1}:${d.range.start.character + 1}-${d.range.end.line + 1}:${d.range.end.character + 1}`;
            answers.set(`codeAction ${at} ${d.code}`, await actions(d.range, { diagnostics: [d] }));
        }
        if (wanted("fixAll") && fixable.length) {
            const start = { line: 0, character: 0 };
            answers.set("fixAll", await actions({ start, end: start }, { diagnostics: [], only: ["source.fixAll"] }));
        }
    }
    await client.close();
    return answers;
}

/** Without the order of a list of places. The reference has none for what it finds in projects that it only loads for a request. */
const unordered = answer => canonical(Array.isArray(answer?.result) ? withoutNumbers(answer.result).map(canonical).sort() : answer);
/** The references of Visual Studio by symbol: each heading with its references, and no numbers, which depend on the order. */
function withoutNumbers(items) {
    if (items[0]?._vs_id === undefined) return items;
    const groups = new Map();
    for (const { _vs_id: id, _vs_definitionId: heading, ...item } of items) heading === undefined ? groups.set(id, [item]) : groups.get(heading).push(item);
    return [...groups.values()];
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
        const shown = answer => canonical(supported(kind, answer));
        if (shown(got) === shown(expected)) { total.same++; continue; }
        if (/^(references|implementation|groupedReferences)/.test(kind) && unordered(got) === unordered(expected)) { total.reordered++; continue; }
        total.different++;
        if (/panic/.test(got?.error?.message ?? "")) total.crashed++;
        if (showDiff) console.log(`${basename(file)} ${key}\n  tsb: ${canonical(got)?.slice(0, +options.width)}\n  ref: ${canonical(expected).slice(0, +options.width)}`);
    }
}
for (const [kind, t] of totals) console.log(`${kind}: ${t.same} same, ${t.reordered ? `${t.reordered} in another order, ` : ""}${t.different} different${t.crashed ? `, ${t.crashed} of them crashes` : ""}`);
process.exitCode = [...totals.values()].some(t => t.different) ? 1 : 0;
