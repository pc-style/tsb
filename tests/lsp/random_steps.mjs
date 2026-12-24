// Chooses the steps of random.mjs: edits as in workspace.mjs, and questions as in questions.mjs. The seed decides all of them.
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { basename, dirname, join, relative } from "node:path";
import { linesOf } from "./questions.mjs";

export function random(seed) {
    let s = (Math.imul(+seed + 1, 2654435761) ^ 0x5bd1e995) >>> 0;
    const below = n => { s = (Math.imul(s, 1103515245) + 12345) >>> 0; return (s >>> 8) % n; };
    return { below, pick: list => list[below(list.length)], chance: percent => below(100) < percent };
}

const isScript = file => /\.[cm]?[jt]sx?$/.test(file);
const stem = file => file.replace(/(\.d)?\.[cm]?[jt]sx?$/, "");

/** What gets typed as lines of their own. */
const LINES = [
    "const zz1 = 1;", "type ZZ<T> = T | string | { a: T };", "// note", "export const zz2 = (x: string | number) => ({ x, y: [x] });", "let zz4: number = 'no';",
    "function zz3<T extends object>(a: T, ...b: (keyof T)[]) { return b; }", "class ZZ6 { p = 1; #q = 'a'; get r() { return this.p; } }", "interface ZZ7 { a?: 1 }",
    "export enum ZZ8 { A, B = 'b' }", "export default 1;", "export = 1;", "export {};", "// @ts-nocheck", "// @ts-ignore", "// @ts-expect-error", "/** @deprecated */",
    "namespace ZZ9 { export const inner = 1; }", "declare global { interface Array<T> { zzGlobal: T } const zzGlobalValue: number; }", "declare module 'zzpkg' { export const augmented: string; }",
    "import 'zzpkg';", "import * as zzp from 'zzpkg';", "import type { ZZPackage } from 'zzpkg';", "zzGlobalValue; [1].zzGlobal;",
    "/// <reference lib=\"es2023\" />", "/// <reference types=\"zztypes\" />", "/// <reference types=\"node\" />", "async function* zz10() { yield* [1]; for await (const a of []) {} }",
    // Broken.
    "zz5.", "}", "{", "`", "/*", "*/", "import { } from", "<div>", "(", "\"", "class {", "function (", "import {", "@", "export", "const = ;", "type = ", "\\u{", "a ? b", "\u2028", "é😀 = '😀",
];
/** Words that change what the rest of the line means. */
const SWAPS = [
    [/\bconst enum\b/, "enum"], [/\benum\b/, "const enum"], [/\binterface\b/, "class"], [/\bconst\b/, "let"], [/\blet\b/, "var"], [/\breadonly /, ""], [/\?:/, ":"], [/(?<=\w):/, "?:"],
    [/\bstring\b/, "number"], [/\bnumber\b/, "string"], [/\bextends\b/, "implements"], [/\bimport type\b/, "import"], [/\bimport\b/, "import type"], [/\bexport \*/, "export type *"],
    [/\basync /, ""], [/\bstatic /, ""], [/\bprivate\b/, "public"], [/\bexport default\b/, "export"], [/=>/, "="], [/\btrue\b/, "false"], [/\bunknown\b/, "any"], [/\bvoid\b/, "never"], [/\bdeclare /, ""],
];

const OPTIONS = {
    strict: [true, false, undefined, "yes"], noImplicitAny: [false], strictNullChecks: [false, true], noUnusedLocals: [true, false], target: ["es2015", "es2022", "esnext"],
    module: ["commonjs", "esnext", "nodenext", "preserve"], moduleResolution: ["bundler", "nodenext", undefined], lib: [["es2020"], ["esnext", "dom"], undefined], types: [[], ["node"], ["zztypes"], ["*"], undefined],
    jsx: ["react-jsx", "preserve", undefined], paths: [{ "@/*": ["./src/*"], zzpath: ["./src/zz1.ts"] }, undefined], allowJs: [true, false], checkJs: [true, false], skipLibCheck: [true, false],
    exactOptionalPropertyTypes: [true], noUncheckedIndexedAccess: [true, false], isolatedDeclarations: [true, false], verbatimModuleSyntax: [true, false], composite: [true, false], declaration: [true, false],
    noLib: [true, undefined], customConditions: [["zz"], undefined], resolveJsonModule: [true, false], moduleDetection: ["force", "legacy", undefined], esModuleInterop: [false, true], isolatedModules: [true, false],
    rootDir: [".", "src", undefined], outDir: ["dist", undefined], preserveSymlinks: [true, undefined], allowImportingTsExtensions: [true, false], zzUnknown: [1, undefined],
    disableSourceOfProjectReferenceRedirect: [true, undefined], erasableSyntaxOnly: [true, undefined], noEmit: [true, false],
};
const PACKAGE = {
    type: ["module", "commonjs", undefined], types: ["./index.d.ts", "./other.d.ts", undefined], main: ["./index.js", "./other.js", undefined], name: ["zzpkg", "zzname"], sideEffects: [false],
    exports: [undefined, "./index.js", { ".": { types: "./index.d.ts" } }, { ".": { zz: "./other.d.ts", default: "./index.d.ts" }, "./package.json": "./package.json" }, { ".": { import: "./index.d.ts", require: "./other.d.ts" } }, {},
        "FILE", { ".": "FILE", "./a": "FILE" }, { ".": { import: "FILE", require: "FILE" } }, { "./*": "./src/*.ts" }],
    imports: [{ "#zz": "./src/zz1.ts" }, { "#zz": "FILE" }, { "#zz": { require: "FILE", default: "FILE" } }, undefined], typesVersions: [{ "*": { "*": ["./other.d.ts"] } }, undefined],
};

/** How often each edit comes, by the kind of run. */
const PROFILES = {
    text: { line: 6, swap: 8, char: 8, removeLine: 6, export: 5, unexport: 5, import: 8, augment: 4, importPath: 8, undo: 10, move: 5, open: 1 },
    mixed: { line: 5, swap: 5, char: 4, removeLine: 2, export: 3, unexport: 3, import: 5, augment: 3, importPath: 4, undo: 5, move: 1, open: 5, close: 5, save: 5, newOpen: 4, create: 5, delete: 4, rename: 5, option: 3, include: 2, packageField: 4, breakJson: 1, installPackage: 2, openJson: 3 },
    disk: { line: 3, swap: 3, char: 1, export: 2, unexport: 2, import: 5, importPath: 2, undo: 2, open: 3, close: 3, save: 3, newOpen: 2, create: 8, delete: 7, rename: 8, option: 8, include: 6, packageField: 8, breakJson: 2, installPackage: 5, extend: 3, openJson: 3 },
};

/** How often each question is asked; 1 when it isn't here. */
const WEIGHTS = { diagnostic: 6, hover: 5, references: 4, definition: 4, completion: 3, rename: 2, renameQuoted: 0, referencesOnly: 0, completionDetails: 1, semanticTokens: 2, codeAction: 2 };

export class Steps {
    constructor(workspace, table, followUps, { seed, profile, edits, ask, skip }) {
        this.ws = workspace;
        this.table = table;
        this.followUps = followUps;
        this.r = random(seed);
        const skipped = (skip ?? "").split(",");
        this.profile = Object.entries(PROFILES[profile || this.r.pick(Object.keys(PROFILES))]).filter(([k]) => edits ? edits.split(",").includes(k) : !skipped.includes(k));
        this.kinds = [...Object.keys(table), ...Object.keys(followUps)].filter(k => ask ? ask.split(",").includes(k) : WEIGHTS[k] !== 0 && !skipped.includes(k))
            .flatMap(k => Array(WEIGHTS[k] ?? 1).fill(k));
        this.next = 1;
        /** Files that are edited and asked about, relative to the project. */
        this.files = this.connected(8);
        this.last = this.files[0];
        this.configs = this.configFiles();
    }

    /** All scripts of the project. */
    scripts() {
        const out = [], visit = (directory, depth) => {
            for (const entry of readdirSync(join(this.ws.root, directory), { withFileTypes: true })) {
                const file = directory ? `${directory}/${entry.name}` : entry.name;
                if (entry.isDirectory() && depth < 8 && !entry.name.startsWith(".") && entry.name !== "node_modules") visit(file, depth + 1);
                else if (entry.isFile() && isScript(file)) out.push(file);
            }
        };
        visit("", 0);
        return out.sort();
    }

    /** Files that import each other, so that an edit matters elsewhere. */
    connected(count) {
        const all = this.scripts(), small = all.filter(f => readFileSync(this.ws.path(f)).length < 40000), out = [];
        for (let tries = 0; out.length < Math.min(count, small.length) && tries < 200; tries++) {
            if (!out.length || this.r.chance(10)) { const f = this.r.pick(small); if (!out.includes(f)) out.push(f); continue; }
            const from = this.r.pick(out), found = this.imports(from).map(i => this.target(from, i.specifier)).filter(f => f && small.includes(f) && !out.includes(f));
            if (found.length) out.push(this.r.pick(found));
        }
        return out;
    }

    configFiles() {
        const out = [], add = file => {
            if (out.includes(file) || !existsSync(this.ws.path(file))) return;
            out.push(file);
            const text = readFileSync(this.ws.path(file), "utf8");
            for (const m of text.matchAll(/"(?:extends|path)"\s*:\s*"(\.[^"]*)"/g)) {
                const next = join(dirname(file), m[1]);
                add(next.endsWith(".json") ? next : existsSync(this.ws.path(next + ".json")) ? next + ".json" : join(next, "tsconfig.json"));
            }
        };
        add("tsconfig.json");
        return out;
    }

    /** The config files, and the package.json files that say something about the files of the script. */
    jsonFiles() {
        const packages = [...this.configs, ...this.files].map(f => join(dirname(f), "package.json"));
        return [...new Set([...this.configs, "package.json", "node_modules/zzpkg/package.json", ...packages])].filter(f => this.ws.exists(f));
    }

    /** The lines with a relative module name: where it starts in the line, and the name. */
    imports(file) {
        return linesOf(this.ws.text(file) ?? "").flatMap((text, line) => {
            const m = /^(?:import|export|\} from|declare module)\b.*(["'])(\.[^"']*)\1/.exec(text) ?? /^(\} from ")(\.[^"']*)"/.exec(text);
            return m ? [{ line, text, character: text.indexOf(m[2]), specifier: m[2] }] : [];
        });
    }

    target(from, specifier) {
        const base = join(dirname(from), specifier).replace(/\.[cm]?[jt]sx?$/, "");
        return [".ts", ".tsx", ".d.ts", ".mts", ".js", "/index.ts"].map(e => base + e).find(f => existsSync(this.ws.path(f)));
    }

    specifier(from, to) {
        let path = relative(dirname(from), stem(to));
        if (!path.startsWith(".")) path = "./" + path;
        return path + this.r.pick(["", "", ".js", ".ts"]);
    }

    // ---- Edits

    lines(file) { return linesOf(this.ws.text(file) ?? ""); }

    type(file, line, character, remove, insert) {
        const text = this.lines(file)[line] ?? "";
        return { do: "type", file, at: { line, text, character }, remove, insert };
    }

    insertLine(file, line, text) { return this.type(file, line, 0, 0, text + "\n"); }

    /** A line that starts a statement, so that most edits leave the file whole. */
    place(file) {
        const all = this.lines(file).flatMap((t, i) => /^(export|const|let|function|type|interface|class|enum|declare|describe|test)\b/.test(t) ? [i] : []);
        return all.length ? this.r.pick(all) : 0;
    }

    /** The lines that match, of which the script's own come first. */
    lineLike(file, pattern) {
        const all = this.lines(file).flatMap((t, i) => pattern.test(t) ? [i] : []), own = all.filter(i => /zz/i.test(this.lines(file)[i]));
        return own.length && this.r.chance(50) ? this.r.pick(own) : all.length ? this.r.pick(all) : undefined;
    }

    /** What an import of a package can name: the project itself and its parts too. */
    packageNames() {
        const own = this.jsonFiles().filter(f => f.endsWith("package.json")).flatMap(f => /"name"\s*:\s*"([^"]+)"/.exec(this.ws.text(f))?.[1] ?? []);
        return [...own, ...own, ...own.map(name => name + "/a"), "zzpkg", "zzpath", "#zz", "#zz", "zzambient", "@/index"];
    }

    exported(file) {
        return [...(this.ws.text(file) ?? "").matchAll(/^export (?:declare )?(?:abstract )?(?:async )?(const enum|const|let|var|function|class|interface|type|enum|namespace) (\w+)/gm)].map(m => ({ kind: m[1], name: m[2] }));
    }

    smallModule(n) {
        const other = this.r.pick(this.files);
        return this.r.pick([
            `export const made${n} = { a: ${n} };\nexport interface Made${n} { a: string }\n`,
            `const enum zzE${n} { A = ${n}, B }\nexport { zzE${n} };\nexport const enum ZZF${n} { A = "a" }\n`,
            `const script${n} = 1;\ninterface Window { zz${n}: string }\ninterface ZZShared { a${n}: number }\n`,
            `export * from "OTHER";\nexport type Made${n} = typeof import("OTHER");\n`,
            `import * as other from "OTHER";\nexport const made${n} = other;\nexport default other;\n`,
            `export function made${n}(a: string): string;\nexport function made${n}(a: number): number;\nexport function made${n}(a: any) { return a; }\n`,
            `declare const ambient${n}: string;\ndeclare module "zzambient" { export const x: number; }\n`,
            `declare global { const zzGlobalValue: string }\nexport const made${n} = zzGlobalValue;\n`,
        ]).replaceAll("OTHER", this.specifier(join(dirname(this.last), "x.ts"), other));
    }

    edit() {
        const { r, ws } = this, n = this.next++;
        const file = r.chance(65) ? this.last : r.pick(this.files), folder = dirname(file);
        const open = [...ws.open.keys()].map(p => relative(ws.root, p));
        const kind = r.pick(this.profile.flatMap(([k, weight]) => Array(weight).fill(k)));
        const text = ws.text(file), first = line => line === undefined ? undefined : this.lines(file)[line];
        const add = f => { if (isScript(f) && !this.files.includes(f)) this.files.push(f); return f; };
        switch (kind) {
            case "line": return this.insertLine(file, r.chance(20) ? 0 : this.place(file), r.pick(LINES));
            case "swap": {
                const [pattern, replacement] = r.pick(SWAPS), line = this.lineLike(file, pattern);
                if (line === undefined) return;
                const m = pattern.exec(first(line));
                return this.type(file, line, m.index, m[0].length, replacement);
            }
            case "char": {
                const line = r.below(this.lines(file).length), length = first(line)?.length ?? 0;
                return this.type(file, line, r.below(length + 1), r.pick([0, 0, 1, 1, 3]), r.pick(["", "", ".", "(", "a", "\"", " ", "}", "<", "\n", "😀", "?."]));
            }
            case "removeLine": { const line = r.chance(50) ? this.lineLike(file, /zz/i) ?? this.place(file) : this.place(file); return this.type(file, line, 0, (first(line)?.length ?? 0) + 1, ""); }
            case "export": { const line = this.lineLike(file, /^(const|let|function|class|interface|type|enum|abstract|namespace)\b/); return line === undefined ? undefined : this.type(file, line, 0, 0, "export "); }
            case "unexport": { const line = this.lineLike(file, /^export (?!\*|\{)/); return line === undefined ? undefined : this.type(file, line, 0, 7, ""); }
            case "import": {
                const to = r.pick(this.files), names = this.exported(to), specifier = r.chance(25) ? r.pick(this.packageNames()) : r.chance(5) ? "./nothing" : this.specifier(file, to);
                if (to === file) return;
                const e = names.length ? r.pick(names) : { kind: "const", name: "missing" }, isType = /interface|type/.test(e.kind);
                return this.insertLine(file, 0, r.pick([
                    `import { ${e.name} as zzi${n} } from "${specifier}"; export ${isType ? `let zzu${n}: zzi${n}` : `const zzu${n} = zzi${n}`};`,
                    `import * as zzi${n} from "${specifier}"; export type ZZu${n} = keyof typeof zzi${n};`, `export * from "${specifier}";`, `import zzi${n} from "${specifier}"; zzi${n}.a;`,
                    `const zzi${n} = import("${specifier}");`, `import zzi${n} = require("${specifier}");`, `/// <reference path="${specifier}" />`, `import type { ${e.name} } from "${specifier}";`,
                ]));
            }
            case "augment": {
                const to = r.pick(this.files), e = this.exported(to).filter(e => /interface|class|namespace|enum/.test(e.kind)), name = e.length ? r.pick(e).name : "ZZNew";
                return this.insertLine(file, 0, `declare module "${this.specifier(file, to)}" { interface ${name} { zzAdded${n}: string } }`);
            }
            case "importPath": {
                const all = this.imports(file);
                if (!all.length) return;
                const i = r.pick(all);
                return this.type(file, i.line, i.character, i.specifier.length, r.chance(10) ? "./nothing" : r.chance(10) ? r.pick(this.packageNames()) : this.specifier(file, r.pick(this.files)));
            }
            case "undo": return open.length ? { do: "undo", file: ws.isOpen(file) ? file : r.pick(open) } : undefined;
            /** The next edits go to another file. */
            case "move": this.last = r.pick(this.files); return ws.isOpen(this.last) ? undefined : { do: "open", file: this.last };
            case "open": { const closed = this.files.filter(f => !ws.isOpen(f)); return closed.length ? { do: "open", file: this.last = r.pick(closed) } : undefined; }
            case "openJson": { const closed = this.jsonFiles().filter(f => !ws.isOpen(f)); return closed.length ? { do: "open", file: r.pick(closed) } : undefined; }
            case "close": return open.length > 1 ? { do: "close", file: r.pick(open) } : undefined;
            case "save": return open.length ? { do: "save", file: ws.isOpen(file) ? file : r.pick(open) } : undefined;
            case "newOpen": return { do: "new", onDisk: r.chance(50), file: this.last = add(join(folder, `zz${n}${r.pick([".ts", ".ts", ".tsx", ".d.ts", ".js"])}`)), text: this.smallModule(n) };
            case "create": {
                // Some take the place of a file that an import leads to now.
                const name = r.pick([`${folder}/zz${n}.ts`, `${folder}/zz${n}.d.ts`, `${folder}/zz1.ts`, stem(file) + ".tsx", stem(file) + ".d.ts", stem(file) + ".js", stem(file) + "/index.ts", "src/zz1.ts", `${folder}/nothing.ts`, `zznew/zz${n}.ts`]);
                if (r.chance(12)) return { do: "write", file: `${folder}/package.json`, text: `{ "type": "${r.pick(["commonjs", "module"])}" }\n` };
                if (r.chance(8)) return { do: "write", file: `${folder}/${r.pick(["tsconfig.json", "jsconfig.json"])}`, text: `{ "compilerOptions": { "strict": true }, "include": ["*"] }\n` };
                return ws.exists(name) ? undefined : { do: "write", file: add(name), text: this.smallModule(n) };
            }
            case "delete": { const target = r.chance(10) && folder !== "." && folder !== "src" ? folder : file; return { do: "delete", file: target }; }
            case "rename": {
                if (r.chance(15) && folder !== ".") return { do: "rename", file: folder, to: `${folder}${n}` };
                const to = join(r.chance(30) ? join(folder, "moved") : folder, r.chance(30) ? basename(r.pick(this.files)) : `zzmoved${n}${/(\.d)?\.\w+$/.exec(file)[0]}`);
                return to === file || ws.exists(to) ? undefined : { do: "rename", file, to: this.last = add(to) };
            }
            case "option": { const name = r.pick(Object.keys(OPTIONS)); return { do: "set", file: r.pick(this.configs), key: ["compilerOptions", name], value: r.pick(OPTIONS[name]) }; }
            case "include": return { do: "set", file: r.pick(this.configs), ...r.pick([
                { key: ["include"], value: ["src"] }, { key: ["include"], value: ["**/*"] }, { key: ["include"] }, { key: ["include"], value: [`${folder}/*.ts`] }, { key: ["exclude"], value: [file] }, { key: ["exclude"] },
                { key: ["files"], value: [file, r.pick(this.files)] }, { key: ["files"] }, { key: ["files"], value: [] },
            ]) };
            case "extend": {
                if (!ws.exists("zzbase.json")) return { do: "write", file: "zzbase.json", text: `{ "compilerOptions": { "strict": ${r.chance(50)}, "noUnusedLocals": true } }\n` };
                if (!this.configs.includes("zzbase.json")) this.configs.push("zzbase.json");
                return { do: "set", file: "tsconfig.json", key: ["extends"], value: r.pick(["./zzbase.json", ["./zzbase.json"], "./zzmissing.json", undefined]) };
            }
            case "packageField": {
                const known = this.jsonFiles().filter(f => f.endsWith("package.json"));
                if (!known.length) return;
                const name = r.pick(Object.keys(PACKAGE)), config = r.pick(known), value = r.pick(PACKAGE[name]);
                const files = JSON.stringify(value ?? null).replace(/FILE/g, () => "./" + relative(dirname(config), r.pick(this.files)));
                return { do: "set", file: config, key: [name], value: value && JSON.parse(files) };
            }
            case "breakJson": { const config = r.pick(this.jsonFiles()); return config && this.type(config, r.below(this.lines(config).length), 0, 0, r.pick(["{\n", "}\n", "// note\n", "\"\n", ",\n"])); }
            case "installPackage": {
                const [name, content] = r.pick([
                    ["node_modules/zzpkg/index.d.ts", `export const fromPackage: number;\nexport interface ZZPackage { a: number }\n`], ["node_modules/zzpkg/other.d.ts", `export const other: string;\nexport interface ZZPackage { b: string }\n`],
                    ["node_modules/zzpkg/package.json", `{ "name": "zzpkg", "version": "1.0.0", "types": "./index.d.ts" }\n`], ["node_modules/@types/zztypes/index.d.ts", `declare const zztypes: string;\n`],
                    ["node_modules/@types/zzpkg/index.d.ts", `export const fromTypes: boolean;\n`], ["node_modules/zzpkg", undefined],
                ]);
                return content === undefined || ws.exists(name) ? { do: "delete", file: name } : { do: "write", file: name, text: content };
            }
        }
        throw new Error(`no edit: ${kind} in ${text?.length}`);
    }

    // ---- Questions

    /** A question about an open file, or undefined when nothing is open. */
    question() {
        const { r, ws } = this, open = [...ws.open.keys()].map(p => relative(ws.root, p)).filter(isScript);
        if (!open.length) return undefined;
        const file = ws.isOpen(this.last) && isScript(this.last) && r.chance(45) ? this.last : r.pick(open), kind = r.pick(this.kinds);
        const text = ws.text(file), places = this.table[this.followUps[kind]?.[0] ?? kind][0](text);
        if (!places.length) return undefined;
        // Where the script has been, half of the time.
        const lines = linesOf(text), own = places.filter(p => /zz|made/i.test(lines[p.at.line]));
        const { at, name } = r.pick(own.length && r.chance(50) ? own : places);
        const step = { do: "ask", kind, file, at: { line: at.line, text: lines[at.line], character: at.character }, name };
        if (this.followUps[kind]) step.pick = r.below(1000);
        return step;
    }
}
