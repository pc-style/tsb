// Edits files on the disk at random and has `--api` update its snapshots, in tsb and in the reference, and compares the answers. Older snapshots
// stay and are asked again, and some updates start from the first one. Most edits change the text of one file, which tsb puts into a copy
// of the project's process. Others change imports, several files, or which files there are.
//   node tests/api/updates.mjs [--tsb PATH] [--ref PATH] [--seeds 1,2,3] [--steps 14]
// Prints the first answers that differ, and ends with 1 if there are any.
import { existsSync, mkdirSync, mkdtempSync, rmSync, unlinkSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { pathToFileURL } from "node:url";

const packages = `${process.env.HOME}/ref/tsc/node_modules`;
const { API } = await import(pathToFileURL(`${packages}/typescript/dist/api/sync/api.js`));
const options = { tsb: "build/tsb", ref: `${packages}/@typescript/typescript-linux-x64/lib/tsc`, seeds: "1,2,3,4,5,6,7,8", steps: "14" };
for (let i = 2; i < process.argv.length; i += 2) {
    const name = process.argv[i].slice(2);
    if (!(name in options)) throw new Error(`unknown option ${process.argv[i]}`);
    options[name] = process.argv[i + 1];
}

const root = mkdtempSync(join(tmpdir(), "updates-")), at = name => join(root, name);
const config = { compilerOptions: { strict: true, target: "es2022", module: "nodenext", declaration: true, outDir: "out", types: [] }, files: ["a.ts", "b.ts", "c.ts", "d.ts", "e.ts"] };
/** The texts that each file can have, and the first of them at the start. The config file doesn't name the last file. */
const texts = {
    "a.ts": ["import { b } from './b.js';\nexport const a: string = b;\n", "import { b } from './b.js';\nexport const a: number = b;\nlet x;\n", "import { b } from './b.js';\nimport { d } from './d.js';\nexport const a = [b, d];\n", "export const a = ;\n"],
    "b.ts": ["export const b = 1;\n", "export const b = 'b';\n", "// only a comment\nexport const b = 'b';\n", "export {};\n", "export { n as b } from './new.js';\n", "import './nothing.js';\nexport const b = 2;\n", ""],
    "c.ts": ["export interface C { c: number }\ndeclare global { interface G { g: 1 } }\n", "export interface C { c: string; d?: C }\ndeclare global { interface G { g: 2; h: 3 } }\n", "export type C = { c: 1 };\n"],
    "d.ts": ["declare const g: G;\nexport const d = g.g;\n", "declare const g: G;\nexport const d = g.h;\nexport class D { #p = 1; accessor q = 2; }\n"],
    "e.ts": ["import type { C } from './c.js';\nimport * as all from './a.js';\nexport function e(c: C) { return [c.c, all.a]; }\n", "import type { C } from './c.js';\nimport * as all from './a.js';\nexport function e<T extends C>(c: T): T['c'] { return all.a; }\n"],
    "new.ts": ["export const n = 1;\n"],
};

/** What one server answers, with a line for each question. */
function run(program, seed) {
    let state = seed * 7919 + 1;
    const pick = list => {
        state = (state * 1103515245 + 12345) % 2147483648;
        return list[Math.floor(state / 65536) % list.length];
    };
    rmSync(root, { recursive: true, force: true });
    mkdirSync(root);
    writeFileSync(at("tsconfig.json"), JSON.stringify(config));
    for (const name of config.files) writeFileSync(at(name), texts[name][0]);
    const api = new API({ tsserverPath: resolve(program), cwd: root }), lines = [];
    const ask = (method, params, tidy = x => x) => {
        let said;
        try { said = tidy(api.client.apiRequest(method, params)); } catch (e) { said = `failed: ${e.message}`; }
        lines.push(`${lines.length} ${method} ${params.file ?? ""}: ${JSON.stringify(said)}`.replaceAll(root, ""));
        return said;
    };
    const errors = list => list.map(d => `${d.fileName?.startsWith(root) ? d.fileName : ""} ${d.pos} ${d.end} ${d.code} ${d.text}`).filter(d => !d.startsWith(" ")).sort();
    const look = held => {
        for (const kind of ["Syntactic", "Semantic", "Suggestion", "Declaration"]) ask(`get${kind}Diagnostics`, held, errors);
        const names = ask("getSourceFileNames", held, list => list.filter(name => name.startsWith(root)).sort());
        for (const file of Array.isArray(names) ? names : []) {
            for (const position of [8, 14, 17, 30]) ask("getSymbolAtPosition", { ...held, file, position }, s => s && [s.name, s.flags]);
        }
        ask("emitToString", held, r => r.outputFiles);
    };
    const update = (snapshot, changes) => {
        const s = api.client.apiRequest("updateSnapshot", { snapshot, changes });
        const files = s.changes?.changedProjects?.[at("tsconfig.json")] ?? {};
        lines.push(`changes ${JSON.stringify([files.changedFiles?.sort(), files.deletedFiles?.sort(), s.projects.map(p => p.dirty)])}`.replaceAll(root, ""));
        return s.snapshot;
    };
    const first = api.client.apiRequest("createSnapshot", { openProjects: [at("tsconfig.json")] });
    const project = first.projects[0].handle, held = [{ snapshot: first.snapshot, project }];
    look(held[0]);
    for (let i = 0; i < Number(options.steps); i++) {
        const base = pick([held.at(-1), held.at(-1), held.at(-1), held[0]]), told = { changed: [], created: [], deleted: [] };
        for (let k = pick([1, 1, 1, 1, 2]); k > 0; k--) {
            const name = pick(Object.keys(texts)), was = existsSync(at(name));
            if (was && pick([false, false, false, false, false, false, true])) {
                unlinkSync(at(name));
                told.deleted.push(at(name));
            } else {
                writeFileSync(at(name), pick(texts[name]));
                told[was ? "changed" : "created"].push(at(name));
            }
        }
        // More than this step's files have changed since the first snapshot.
        const fileNotifications = base === held[0] && held.length > 1 ? { invalidateAll: true } : told;
        held.push({ snapshot: update(base.snapshot, { fileNotifications, ...(pick([true, true, false]) ? { ensurePrograms: true } : {}) }), project });
        if (pick([true, true, false])) look(held.at(-1));
        look(pick(held));
        if (held.length > 3) ask("release", { snapshot: held.splice(1, 1)[0].snapshot });
    }
    for (const one of held) look(one);
    api.close();
    return lines;
}

let differ = false;
try {
    for (const seed of options.seeds.split(",").map(Number)) {
        const reference = run(options.ref, seed), ours = run(options.tsb, seed);
        const rows = reference.map((_, i) => i).filter(i => reference[i] !== ours[i]);
        for (const i of rows.slice(0, 3)) console.log(`reference: ${reference[i].slice(0, 300)}\ntsb:       ${ours[i]?.slice(0, 300)}`);
        console.log(`seed ${seed}: ${rows.length} of ${reference.length} answers differ`);
        if (rows.length > 0 || ours.length !== reference.length) differ = true;
    }
} finally { rmSync(root, { recursive: true, force: true }); }
process.exit(differ ? 1 : 0);
