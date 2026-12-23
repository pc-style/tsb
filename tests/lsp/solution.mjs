// Asks tsb and the reference the same questions about a solution whose projects refer to each other, and prints how many answers
// are the same. The solution is asked about before it's built, when it's built, and with disableSourceOfProjectReferenceRedirect,
// where answers go through declaration maps.
//   node tests/lsp/solution.mjs [--tsb PATH] [--ref PATH] [--only references,rename] [--diff [--width 600]]
// --write DIRECTORY only writes the solution there, for random.mjs.
// With the redirect disabled, a few implementations differ: a parameter property has two places in the declaration file, and which of
// them the reference takes depends on how its sort leaves equal elements.
import { execFileSync, spawnSync } from "node:child_process";
import { mkdirSync, mkdtempSync, rmSync, symlinkSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";

const options = { width: "600", tsb: "build/tsb", ref: `${process.env.HOME}/ref/tsc/node_modules/.bin/tsc`, only: "diagnostic,documentSymbol,hover,definition,typeDefinition,implementation,references,referencesOnly,prepareRename,rename,"
    + "groupedReferences,prepareCallHierarchy,incomingCalls,outgoingCalls,codeLens,codeLensResolve,workspaceSymbol" };
const settings = JSON.stringify({ "js/ts": { referencesCodeLens: { enabled: true, showOnAllFunctions: true },
    implementationsCodeLens: { enabled: true, showOnInterfaceMethods: true, showOnAllClassMethods: true } } });
const passed = [];
for (let i = 2; i < process.argv.length; i++) {
    if (process.argv[i] === "--diff") passed.push("--diff");
    else options[process.argv[i].slice(2)] = process.argv[++i];
}

const sources = {
    "core/package.json": `{ "name": "core", "types": "./dist/index.d.ts", "main": "./dist/index.js" }\n`,
    "core/src/shapes.ts": `export interface Shape { kind: string; size: number }
export class Circle implements Shape {
  kind = "circle";
  constructor(public size: number) {}
  grow(by: number): Circle { return new Circle(this.size + by); }
}
export const unit: Shape = new Circle(1);
`,
    "core/src/helper.ts": `import { Shape } from "./shapes";
export function helper(s: Shape) { return s.size; }
function onlyHere() { return helper({ kind: "x", size: 2 }); }
onlyHere();
`,
    "core/src/index.ts": `export * from "./shapes";\nexport { helper as coreHelper } from "./helper";\n`,
    "lib/src/index.ts": `import { Shape, Circle, coreHelper } from "../../core/src/index";
export class Square implements Shape { kind = "square"; size = 4 }
export const total = coreHelper(new Circle(2).grow(1)) + coreHelper(new Square());
export type { Shape };
`,
    "app/src/main.ts": `import { Square, total, Shape } from "../../lib/src/index";
import { Circle, unit } from "core";
const shapes: Shape[] = [new Square(), new Circle(3), unit];
export const sizes = shapes.map(s => s.size + total);
`,
    "tests/core.test.ts": `import { Circle } from "../core/dist/index";\nimport { helper } from "../core/src/helper";\nhelper(new Circle(1));\n`,
};
const files = Object.keys(sources).filter(name => name.endsWith(".ts"));

function write(root, more) {
    const config = (name, compilerOptions, references, include) => writeFileSync(join(root, name, "tsconfig.json"), JSON.stringify({
        compilerOptions: { strict: true, module: "esnext", moduleResolution: "bundler", target: "es2022", ...compilerOptions, ...more },
        references: references.map(path => ({ path: `../${path}` })), include,
    }));
    for (const [name, text] of Object.entries(sources)) {
        mkdirSync(dirname(join(root, name)), { recursive: true });
        writeFileSync(join(root, name), text);
    }
    const composite = { composite: true, declarationMap: true, rootDir: "src", outDir: "dist" };
    config("core", composite, [], ["src"]);
    config("lib", composite, ["core"], ["src"]);
    config("app", composite, ["lib", "core"], ["src"]);
    config("tests", { noEmit: true }, ["core"], ["*.ts"]);
    writeFileSync(join(root, "tsconfig.json"), JSON.stringify({ files: [], references: ["core", "lib", "app", "tests"].map(path => ({ path: `./${path}` })) }));
    mkdirSync(join(root, "node_modules"));
    symlinkSync("../core", join(root, "node_modules/core"));
}

if (options.write) {
    write(options.write, {});
    process.exit();
}
let failed = false;
for (const [title, more, build] of [["not built", {}, false], ["built", {}, true], ["without redirect", { disableSourceOfProjectReferenceRedirect: true }, true]]) {
    const root = mkdtempSync(join(tmpdir(), "solution-"));
    write(root, more);
    if (build) execFileSync(options.ref, ["-b", root]);
    const servers = ["--tsb", options.tsb, "--ref", options.ref, "--root", root], paths = files.map(name => join(root, name));
    console.log(`# ${title}`);
    for (const args of [["compare.mjs", ...servers, "--serial", "--only", options.only, "--settings", settings, "--width", options.width, ...passed, ...paths], ["file_renames.mjs", ...servers, ...paths, join(root, "core/src")]]) {
        const ran = spawnSync(process.execPath, [join(import.meta.dirname, args[0]), ...args.slice(1)], { encoding: "utf8", maxBuffer: 1 << 30 });
        failed ||= ran.status !== 0;
        console.log(passed.length ? ran.stdout.trimEnd() : ran.stdout.trimEnd().split("\n").filter(line => /^(\w+: )?\d+ same/.test(line)).join("\n"));
    }
    rmSync(root, { recursive: true });
}
process.exitCode = failed ? 1 : 0;
