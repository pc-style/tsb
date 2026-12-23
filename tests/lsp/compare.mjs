// Asks tsb and the reference the same questions about real files, and prints where the answers differ.
//   node tests/lsp/compare.mjs [--tsb PATH] [--ref PATH] [--only diagnostic,hover] [--diff [--width 600]] [--serial] FILE...
// Every file is opened in a directory of its own with a tsconfig.json, unless --root names a project that has it.
// The reference answers questions side by side, and an answer can depend on what a checker was asked before. --serial waits for
// each answer before it asks again.
import { cpSync, mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { basename, join, resolve } from "node:path";
import { pathToFileURL } from "node:url";
import { Client } from "./client.mjs";

const options = { tsb: "build/tsb", ref: `${process.env.HOME}/ref/tsc/node_modules/.bin/tsc`, only: "", root: "", options: "{}", width: "600" };
const files = [];
let showDiff = false, serial = false;
for (let i = 2; i < process.argv.length; i++) {
    const a = process.argv[i];
    if (a === "--diff") showDiff = true;
    else if (a === "--serial") serial = true;
    else if (a.startsWith("--")) options[a.slice(2)] = process.argv[++i];
    else files.push(a);
}

const position = p => ({ position: p });
/** What to ask at each identifier. */
const atIdentifiers = {
    hover: ["textDocument/hover", position],
    hoverExpanded: ["textDocument/hover", p => ({ position: p, verbosityLevel: 1 })],
    definition: ["textDocument/definition", position],
    typeDefinition: ["textDocument/typeDefinition", position],
    implementation: ["textDocument/implementation", position],
    references: ["textDocument/references", p => ({ position: p, context: { includeDeclaration: true } })],
    referencesOnly: ["textDocument/references", p => ({ position: p, context: { includeDeclaration: false } })],
    documentHighlight: ["textDocument/documentHighlight", position],
    prepareRename: ["textDocument/prepareRename", position],
    rename: ["textDocument/rename", p => ({ position: p, newName: "renamed" })],
    renameQuoted: ["textDocument/rename", p => ({ position: p, newName: "not a \"name\"" })],
    signatureHelp: ["textDocument/signatureHelp", position],
    completion: ["textDocument/completion", position],
    selectionRange: ["textDocument/selectionRange", p => ({ positions: [p] })],
    semanticTokensRange: ["textDocument/semanticTokens/range", p => ({ range: { start: p, end: { line: p.line + 2, character: 0 } } })],
};
/** What to ask where an argument may start or end: after each `(`, `,` and `<`, and at each `)`. */
const atArguments = {
    signatureHelp: ["textDocument/signatureHelp", position],
};
/** What to ask once per file. */
const atFiles = {
    diagnostic: ["textDocument/diagnostic", () => ({})],
    documentSymbol: ["textDocument/documentSymbol", () => ({})],
    inlayHint: ["textDocument/inlayHint", text => ({ range: { start: { line: 0, character: 0 }, end: { line: text.split(/\r\n|\r|\n/).length, character: 0 } } })],
    foldingRange: ["textDocument/foldingRange", () => ({})],
    semanticTokens: ["textDocument/semanticTokens/full", () => ({})],
};
const wanted = name => options.only === "" || options.only.split(",").includes(name);

const capabilities = {
    experimental: { hoverVerbosityLevel: true },
    textDocument: {
        hover: { contentFormat: ["markdown", "plaintext"] },
        publishDiagnostics: { relatedInformation: true, tagSupport: { valueSet: [1, 2] } },
        diagnostic: { relatedInformation: true, tagSupport: { valueSet: [1, 2] } },
        documentSymbol: { hierarchicalDocumentSymbolSupport: true },
        definition: { linkSupport: true },
        typeDefinition: { linkSupport: true },
        implementation: { linkSupport: true },
        rename: { prepareSupport: true },
        foldingRange: { lineFoldingOnly: true, foldingRange: { collapsedText: true } },
        semanticTokens: {
            requests: { full: true, range: true },
            tokenTypes: ["namespace", "type", "class", "enum", "interface", "struct", "typeParameter", "parameter", "variable", "property", "enumMember", "event", "function", "method", "macro", "keyword", "modifier", "comment", "string", "number", "regexp", "operator", "decorator"],
            tokenModifiers: ["declaration", "definition", "readonly", "static", "deprecated", "abstract", "async", "modification", "documentation", "defaultLibrary", "local"],
            formats: ["relative"],
        },
        signatureHelp: { signatureInformation: { documentationFormat: ["markdown"], parameterInformation: { labelOffsetSupport: true }, activeParameterSupport: true } },
    },
};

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

const initializationOptions = {
    userPreferences: {
        includeInlayParameterNameHints: "all", includeInlayFunctionParameterTypeHints: true, includeInlayVariableTypeHints: true,
        includeInlayPropertyDeclarationTypeHints: true, includeInlayFunctionLikeReturnTypeHints: true, includeInlayEnumMemberValueHints: true,
    },
};

/** JSON with sorted keys, so that only contents count. Each compiler has its lib files somewhere else. */
const canonical = value => JSON.stringify(value, (_, v) => v && typeof v === "object" && !Array.isArray(v)
    ? Object.fromEntries(Object.entries(v).sort(([a], [b]) => a < b ? -1 : 1)) : v)
    ?.replaceAll(/(?:file|bundled):\/\/[^"]*\/(lib\.[\w.]*d\.ts)/g, "$1");

/** The reference's answer without the completions that tsb leaves out: auto-imports, all cases of a switch, and JSDoc templates. */
function supported(kind, answer) {
    if (kind !== "completion" || !answer?.result?.items) return answer;
    const items = answer.result.items.filter(i => !(i.data?.autoImport || i.data?.source === "SwitchCases/" || i.label === "/** */"));
    return { result: items.length ? { ...answer.result, items } : null };
}

/** Lists follow the files of the program, and in the reference an open file moves away from its place there. Their order doesn't count. */
const listed = (kind, answer) => /^(references|implementation)/.test(kind) && Array.isArray(answer?.result)
    ? { result: answer.result.map(canonical).sort() } : answer;

async function ask(server, root, file, text) {
    const client = server === "tsb" ? new Client(resolve(options.tsb), ["--lsp", "--stdio"], root) : new Client(options.ref, ["--lsp", "--stdio"], root);
    await client.initialize(root, { capabilities, initializationOptions });
    client.open(file, text);
    const uri = pathToFileURL(file).href;
    const answers = new Map();
    const pending = [];
    const add = (key, method, params) => {
        const request = () => client.request(method, { textDocument: { uri }, ...params }).then(a => answers.set(key, a));
        pending.push(serial && pending.length ? pending.at(-1).then(request) : request());
    };
    for (const [name, [method, params]] of Object.entries(atFiles)) if (wanted(name)) add(name, method, params(text));
    for (const [places, questions] of [[names(text), atIdentifiers], [argumentEdges(text), atArguments]]) {
        for (const { at, name } of places) {
            for (const [kind, [method, params]] of Object.entries(questions)) {
                if (wanted(kind)) add(`${kind} ${at.line + 1}:${at.character + 1} ${name}`, method, params(at));
            }
        }
    }
    await Promise.all(pending);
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
        const total = totals.get(kind) ?? { same: 0, different: 0, crashed: 0 };
        totals.set(kind, total);
        const got = ours.get(key);
        const shown = answer => canonical(listed(kind, supported(kind, answer)));
        if (shown(got) === shown(expected)) { total.same++; continue; }
        total.different++;
        if (/panic/.test(got?.error?.message ?? "")) total.crashed++;
        if (showDiff) console.log(`${basename(file)} ${key}\n  tsb: ${canonical(got)?.slice(0, +options.width)}\n  ref: ${canonical(expected).slice(0, +options.width)}`);
    }
}
for (const [kind, t] of totals) console.log(`${kind}: ${t.same} same, ${t.different} different${t.crashed ? `, ${t.crashed} of them crashes` : ""}`);
process.exitCode = [...totals.values()].some(t => t.different) ? 1 : 0;
