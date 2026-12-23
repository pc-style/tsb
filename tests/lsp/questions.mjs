// What the comparisons ask a language server, where they ask it, and which differences between two answers count.
import { canonical } from "./client.mjs";

export const linesOf = text => text.split(/\r\n|\r|\n/);

// ---- Places in a text: `{ at, name }`, without a name for the whole file

/** The names in a text, by a scan that also finds words in comments, where both servers should be silent. */
const names = text => linesOf(text).flatMap((line, i) => [...line.matchAll(/[\p{L}_$][\p{L}\p{N}_$]*/gu)]
    .map(m => ({ at: { line: i, character: m.index }, name: m[0] })));
/** Where an argument may start or end: after each `(`, `,` and `<`, and at each `)`. */
const argumentEdges = text => linesOf(text).flatMap((line, i) => [...line.matchAll(/[(,<)]/g)]
    .map(m => ({ at: { line: i, character: m.index + (m[0] === ")" ? 0 : 1) }, name: m[0] })));
/** After each character that formats what comes before it: `{`, `}`, `;` and a line break. */
const typed = text => linesOf(text).flatMap((line, i, lines) => [
    ...[...line.matchAll(/[{};]/g)].map(m => ({ at: { line: i, character: m.index + 1 }, name: m[0] })),
    ...i + 1 < lines.length ? [{ at: { line: i + 1, character: 0 }, name: "\n" }] : [],
]);
const tagEnds = text => linesOf(text).flatMap((line, i) => [...line.matchAll(/>/g)].map(m => ({ at: { line: i, character: m.index + 1 }, name: m[0] })));
const lineStarts = text => linesOf(text).map((line, i) => ({ at: { line: i, character: 0 }, name: line }));
const once = () => [{ at: { line: 0, character: 0 } }];

// ---- Questions

const position = p => ({ position: p });
const nothing = () => ({});
/** Two lines from a place on. */
const twoLines = p => ({ range: { start: p, end: { line: p.line + 2, character: 0 } } });
const wholeFile = (start, text) => ({ range: { start, end: { line: linesOf(text).length, character: 0 } } });
const sourceAction = kind => (p, _, text) => ({ ...wholeFile(p, text), context: { diagnostics: [], only: [kind] } });

/** By kind: where to ask, the request, and its parameters besides the document, from the place, its name, the file's text and URI. */
export const questions = formattingOptions => ({
    formatting: [once, "textDocument/formatting", () => ({ options: formattingOptions })],
    diagnostic: [once, "textDocument/diagnostic", nothing],
    documentSymbol: [once, "textDocument/documentSymbol", nothing],
    codeLens: [once, "textDocument/codeLens", nothing],
    inlayHint: [once, "textDocument/inlayHint", (p, _, text) => wholeFile(p, text)],
    foldingRange: [once, "textDocument/foldingRange", nothing],
    semanticTokens: [once, "textDocument/semanticTokens/full", nothing],
    organizeImports: [once, "textDocument/codeAction", sourceAction("source.organizeImports.ts")],
    sortImports: [once, "textDocument/codeAction", sourceAction("source.sortImports.ts")],
    removeUnusedImports: [once, "textDocument/codeAction", sourceAction("source.removeUnusedImports.ts")],
    fileRename: [once, "workspace/willRenameFiles", (_p, _name, _text, uri) => ({ files: [{ oldUri: uri, newUri: uri.replace(/(\.d)?\.\w+$/, "Renamed$&") }] })],

    hover: [names, "textDocument/hover", position],
    hoverExpanded: [names, "textDocument/hover", p => ({ position: p, verbosityLevel: 1 })],
    definition: [names, "textDocument/definition", position],
    typeDefinition: [names, "textDocument/typeDefinition", position],
    sourceDefinition: [names, "custom/textDocument/sourceDefinition", position],
    implementation: [names, "textDocument/implementation", position],
    references: [names, "textDocument/references", p => ({ position: p, context: { includeDeclaration: true } })],
    referencesOnly: [names, "textDocument/references", p => ({ position: p, context: { includeDeclaration: false } })],
    groupedReferences: [names, "textDocument/_vs_references", p => ({ position: p, context: { includeDeclaration: true } })],
    documentHighlight: [names, "textDocument/documentHighlight", position],
    linkedEditingRange: [names, "textDocument/linkedEditingRange", position],
    prepareCallHierarchy: [names, "textDocument/prepareCallHierarchy", position],
    prepareRename: [names, "textDocument/prepareRename", position],
    rename: [names, "textDocument/rename", p => ({ position: p, newName: "renamed" })],
    renameQuoted: [names, "textDocument/rename", p => ({ position: p, newName: "not a \"name\"" })],
    signatureHelp: [text => [...names(text), ...argumentEdges(text)], "textDocument/signatureHelp", position],
    completion: [names, "textDocument/completion", position],
    multiDocumentHighlight: [names, "custom/textDocument/multiDocumentHighlight", (p, _name, _text, uri) => ({ position: p, filesToSearch: [uri] })],
    workspaceSymbol: [names, "workspace/symbol", (_p, name) => ({ query: name })],
    selectionRange: [names, "textDocument/selectionRange", p => ({ positions: [p] })],
    semanticTokensRange: [names, "textDocument/semanticTokens/range", twoLines],

    onTypeFormatting: [typed, "textDocument/onTypeFormatting", (p, ch) => ({ position: p, ch, options: formattingOptions })],
    autoInsert: [tagEnds, "textDocument/_vs_onAutoInsert", (p, ch, _text, uri) => ({ _vs_textDocument: { uri }, _vs_position: p, _vs_ch: ch, _vs_options: formattingOptions })],
    rangeFormatting: [lineStarts, "textDocument/rangeFormatting", p => ({ ...twoLines(p), options: formattingOptions })],
    /** The middle of the line. */
    rangeFormattingInside: [lineStarts, "textDocument/rangeFormatting", (p, line) => ({
        range: { start: { line: p.line, character: Math.floor(line.length / 3) }, end: { line: p.line, character: Math.ceil(line.length * 2 / 3) } }, options: formattingOptions,
    })],
});

/** The errors that tsb has fixes for: a missing type annotation with `isolatedDeclarations`, and a class that lacks members of an interface. */
const fixable = result => (result?.items ?? []).filter(({ code }) => code >= 9005 && code <= 9039 || code === 2420 || code === 2720);
const actions = (uri, range, context) => ["textDocument/codeAction", { textDocument: { uri }, range, context }];
const calls = method => ["prepareCallHierarchy", result => (result ?? []).map(item => [item.name, method, { item }])];

/** What to ask about the answer to another question: its kind, and from its result a list of labels, requests and parameters. */
export const followUps = {
    incomingCalls: calls("callHierarchy/incomingCalls"),
    outgoingCalls: calls("callHierarchy/outgoingCalls"),
    codeLensResolve: ["codeLens", result => (result ?? []).map(lens =>
        [`${lens.range.start.line + 1}:${lens.range.start.character + 1} ${lens.data.kind}`, "codeLens/resolve", lens])],
    /** Three of the completions at a name, of those that are in the list with and without auto-imports. */
    completionDetails: ["completion", result => {
        const items = (supported("completion", { result }).result?.items ?? []).filter(i => !canHide(i));
        return [...new Set([items[0], items[Math.floor(items.length / 2)], items.at(-1)])].filter(Boolean).map(i => [i.label, "completionItem/resolve", i]);
    }],
    codeAction: ["diagnostic", (result, uri) => fixable(result).map(d =>
        [`${d.range.start.line + 1}:${d.range.start.character + 1}-${d.range.end.line + 1}:${d.range.end.character + 1} ${d.code}`, ...actions(uri, d.range, { diagnostics: [d] })])],
    fixAll: ["diagnostic", (result, uri) => {
        const start = { line: 0, character: 0 };
        return fixable(result).length ? [["", ...actions(uri, { start, end: start }, { diagnostics: [], only: ["source.fixAll"] })]] : [];
    }],
};

// ---- Answers

/** An answer without what tsb leaves out, auto-imports, and without orders that the reference doesn't fix. */
export function supported(kind, answer) {
    // The reference leaves out a position of 0 in what only the server reads.
    if (/^completion/.test(kind)) answer = JSON.parse(JSON.stringify(answer ?? null), (key, value) => key === "position" && value === 0 ? undefined : value);
    if (kind === "completion" && answer?.result?.items) {
        const items = answer.result.items.filter(i => !i.data?.autoImport);
        // The reference gives paths in no fixed order: files (17), directories (19) and modules (9).
        if (items.every(i => [17, 19, 9].includes(i.kind))) items.sort((a, b) => a.label < b.label ? -1 : a.label > b.label ? 1 : 0);
        return { result: items.length ? { ...answer.result, items } : null };
    }
    // Calls have no order when their first places are the same.
    if (/Calls$/.test(kind) && answer?.result) return { result: sorted(answer.result) };
    return answer;
}

/** Keywords (14) and the other names in a JavaScript file (1) aren't listed beside an auto-import of the same name. */
const canHide = item => item.kind === 14 || item.kind === 1;

const sorted = list => list.map(x => [canonical(x), x]).sort(([a], [b]) => a < b ? -1 : a > b ? 1 : 0).map(([, x]) => x);

/** The references of Visual Studio by symbol: each heading with its references, and no numbers, which depend on the order. */
function withoutNumbers(items) {
    if (items[0]?._vs_id === undefined) return items;
    const groups = new Map();
    for (const { _vs_id: id, _vs_definitionId: heading, ...item } of items) heading === undefined ? groups.set(id, [item]) : groups.get(heading).push(item);
    return [...groups.values()].map(([heading, ...places]) => [heading, ...sorted(places)]);
}

/** "same", "reordered" when only the order of a list of places differs, or "different". */
export function compareAnswers(kind, got, want) {
    if (kind === "completion") {
        const imported = new Set([got, want].flatMap(answer => answer?.result?.items ?? []).filter(i => i.data?.autoImport).map(i => i.label));
        [got, want] = [got, want].map(answer => answer?.result?.items ? { result: { ...answer.result, items: answer.result.items.filter(i => !canHide(i) || !imported.has(i.label)) } } : answer);
    }
    // Both stopped, as tsb does on purpose where the reference panics. The reference adds the place in its own code.
    if (got?.error?.code === -32603 && want?.error?.code === -32603) return "same";
    const [a, b] = [supported(kind, got), supported(kind, want)];
    if (canonical(a) === canonical(b)) return "same";
    // The reference has no order for what it finds in projects that it only loads for a request, for the names of a JavaScript file, or
    // for the files of a project once some have come or gone.
    const unordered = answer => {
        const r = answer?.result, key = Array.isArray(r) ? undefined : r?.items ? "items" : "documentChanges", list = key ? r?.[key] : withoutNumbers(r);
        if (r?.changes) return canonical(Object.entries(r.changes).map(([uri, edits]) => [canonical(uri), sorted(edits)]).sort());
        return canonical(Array.isArray(list) ? key ? { ...r, [key]: sorted(list) } : sorted(list) : answer);
    };
    if (/^(references|groupedReferences|implementation|rename|fileRename|workspaceSymbol|completion$)/.test(kind) && unordered(a) === unordered(b)) return "reordered";
    return "different";
}
