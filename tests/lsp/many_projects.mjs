// Asks tsb and the reference for the references, renames and callers of every name in a package that 20 projects use, and prints how many
// answers are the same. More projects than tsb keeps a process for, so it only asks those that can find something new: each project here
// uses the package in another way that could fool that. All names are asked for four times: when nothing is known of the projects yet, when
// it is, after edits that give some projects a new use, and after files came that do so and one went.
//   node tests/lsp/many_projects.mjs [--tsb PATH] [--ref PATH] [--diff]
// The order of the places isn't compared, because the reference's depends on which project is done first.
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { capabilities, Client, uriOf } from "./client.mjs";

const options = { tsb: "build/tsb", ref: `${process.env.HOME}/ref/tsc/node_modules/@typescript/typescript-linux-x64/lib/tsc` };
let shows = false;
for (let i = 2; i < process.argv.length; i++) if (process.argv[i] === "--diff") shows = true; else options[process.argv[i].slice(2)] = process.argv[++i];

const core = {
    "shapes.ts": `export interface Shape { kind: string; size: number }
export class Circle implements Shape {
  kind = "circle";
  constructor(public size: number) {}
  grow(by: number): Circle { return new Circle(this.size + by); }
  static unit(): Circle { return new this(1); }
}
export function area(s: Shape): number { return s.size; }
export const colors = { red: 1, blue: 2 };
export type Color = keyof typeof colors;
`,
    "main.ts": `import { area, Shape } from "./shapes";\nexport default function run(s: Shape) { return area(s); }\nexport { area as surface };\n`,
    "settings.ts": `export interface Settings { dark: boolean }\nexport declare const settings: Settings;\nsettings.dark;\n`,
    "globals.ts": `export {};\ndeclare global { interface Error { origin?: string }\n  var shared: { count: number } }\nnew Error("x").origin;\nshared.count;\n`,
    "index.ts": `export * from "./shapes";\nexport * as shapes from "./shapes";\nexport { default as start } from "./main";\nexport { surface } from "./main";\nimport "./globals";\n`,
};
const S = `"../../core/src/shapes"`, M = `"../../core/src/main"`, I = `"../../core/src/index"`;
const uses = [
    `import { Shape, area } from ${S};\nexport const a = area({ kind: "a", size: 1 } as Shape);\n`,
    `import { area as measure, Circle as Round } from ${S};\nexport const a = measure(new Round(2).grow(1));\n`,
    `import anything from ${M};\nexport const a = anything({ kind: "a", size: 1 });\n`,
    `import { default as other, surface } from ${M};\nother({ kind: "b", size: surface({ kind: "c", size: 2 }) });\n`,
    `import * as all from ${S};\nall.area(new all.Circle(1));\nall.colors.red;\n`,
    `import { start, shapes } from ${I};\nstart(new shapes.Circle(1));\n`,
    `export { area as renamedHere } from ${S};\n`,
    `import { renamedHere } from "../../p6/src/a";\nrenamedHere({ kind: "d", size: 3 });\n`,
    `import { Circle } from ${S};\nexport class Oval extends Circle { constructor() { super(2); } grow() { return this; } }\n`,
    `import { Oval } from "../../p8/src/a";\nnew Oval().grow().size;\nclass Same extends Oval {}\nnew Same().kind;\n`,
    `import { settings } from "../../core/src/settings";\ndeclare module "../../core/src/settings" { interface Settings { wide: boolean } }\nsettings.wide && settings.dark;\n`,
    `import "../../core/src/globals";\nshared.count++;\nnew Error("y").origin;\n`,
    `import type { Color, Shape } from ${S};\nconst c: Color = "red";\nexport const s: Pick<Shape, "size"> = { size: 1 };\n`,
    `void import(${S}).then(m => m.area(m.Circle.unit()));\n`,
    `import { colors } from ${S};\nconst { red, blue: other } = colors;\ncolors["blue"] + red + other;\n`,
    `const area = 1;\nexport const size = area;\n`,
    `import { surface } from ${I};\nexport default surface;\n`,
    `import whatever from "../../p16/src/a";\nwhatever({ kind: "e", size: 4 });\n`,
    `export const alone = 1;\n`,
    `import { waited } from "../made/late";\nwaited({ kind: "g", size: 6 });\n`,
];
const later = { 3: `import { area } from ${S};\narea({ kind: "new", size: 9 });\n`, 6: `export { Circle as renamedHere } from ${S};\n`, 15: `import again from ${M};\nagain({ kind: "f", size: 5 });\n` };

// The first is only found by an `include`, and the second only by the import that has waited for it.
const made = { "p18/src/new.ts": `import { area, colors } from ${S};\narea({ kind: "h", size: colors.red });\n`, "p19/made/late.ts": `export { area as waited } from ${S};\n` };
const gone = "p12/src/a.ts";

const root = mkdtempSync(join(tmpdir(), "many-projects-")), texts = new Map();
const write = (name, text) => { mkdirSync(dirname(join(root, name)), { recursive: true }); writeFileSync(join(root, name), text); };
const compilerOptions = { composite: true, strict: true, module: "esnext", moduleResolution: "bundler", target: "es2022", types: [], outDir: "dist", rootDir: ".." };
for (const [name, text] of Object.entries(core)) texts.set(`core/src/${name}`, text);
uses.forEach((text, i) => texts.set(`p${i}/src/a.ts`, text));
for (const [name, text] of texts) write(name, text);
const directories = ["core", ...uses.keys().map(i => `p${i}`)];
for (const name of directories) {
    const needs = [...(texts.get(`${name}/src/a.ts`) ?? "").matchAll(/\.\.\/\.\.\/(\w+)\/src/g)].map(m => m[1]);
    const references = [...new Set(name === "core" ? [] : ["core", ...needs])].map(path => ({ path: `../${path}` }));
    write(`${name}/tsconfig.json`, JSON.stringify({ compilerOptions, include: ["src"], references }));
}
write("tsconfig.json", JSON.stringify({ files: [], references: directories.map(path => ({ path })) }));

const names = Object.keys(core).flatMap(file => core[file].split("\n").flatMap((text, line) =>
    [...text.matchAll(/[A-Za-z_]\w*/g)].map(m => ({ file: `core/src/${file}`, name: m[0], position: { line, character: m.index } }))));
// The lib files are in tsb itself.
const sorted = value => Array.isArray(value) ? value.map(v => JSON.stringify(sorted(v))).sort()
    : value && typeof value === "object" ? Object.fromEntries(Object.entries(value).map(([k, v]) => [k, sorted(v)]).sort(([a], [b]) => a < b ? -1 : 1)) : value;
const places = result => JSON.stringify(sorted(result)).replaceAll(uriOf(root), "").replace(/(bundled|file):\/\/[^" ]*?\/(lib\.[\w.]*d\.ts)/g, "$2");

async function answers(executable) {
    const c = new Client(resolve(executable), ["--lsp", "--stdio"], root), out = [];
    await c.initialize(root, { capabilities });
    const open = name => c.open(join(root, name), readFileSync(join(root, name), "utf8"));
    for (const name of texts.keys()) if (name.startsWith("core/")) open(name);
    const ask = async round => {
        for (const { file, name, position } of names) {
            const textDocument = { uri: uriOf(join(root, file)) }, add = (what, a) => out.push([`${round} ${what} ${name} ${file}:${position.line + 1}`, a.error ? "an error" : places(a.result ?? null)]);
            add("references", await c.request("textDocument/references", { textDocument, position, context: { includeDeclaration: true } }));
            add("rename", await c.request("textDocument/rename", { textDocument, position, newName: "other" }));
            const item = (await c.request("textDocument/prepareCallHierarchy", { textDocument, position })).result?.[0];
            if (item) add("callers", await c.request("callHierarchy/incomingCalls", { item }));
        }
    };
    await ask("first");
    await ask("again");
    for (const [i, text] of Object.entries(later)) {
        open(`p${i}/src/a.ts`);
        c.notify("textDocument/didChange", { textDocument: { uri: uriOf(join(root, `p${i}/src/a.ts`)), version: 2 }, contentChanges: [{ text }] });
    }
    await ask("edited");
    const tell = (name, type) => c.notify("workspace/didChangeWatchedFiles", { changes: [{ uri: uriOf(join(root, name)), type }] });
    for (const [name, text] of Object.entries(made)) { write(name, text); tell(name, 1); }
    rmSync(join(root, gone));
    tell(gone, 3);
    await ask("files came and went");
    await c.close();
    for (const name of Object.keys(made)) rmSync(join(root, name));
    write(gone, texts.get(gone));
    return out;
}
const ours = await answers(options.tsb), theirs = await answers(options.ref);
rmSync(root, { recursive: true });
let same = 0;
ours.forEach(([question, answer], i) => {
    if (answer === theirs[i][1]) return same++;
    console.log(`different: ${question}`);
    if (shows) console.log(`  tsb ${answer}\n  tsc ${theirs[i][1]}`);
});
console.log(`${same} same, ${ours.length - same} different`);
process.exitCode = same === ours.length ? 0 : 1;
