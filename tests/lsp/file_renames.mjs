// Asks tsb and the reference what else changes when files and directories of a project are renamed, and prints where they differ.
//   node tests/lsp/file_renames.mjs [--tsb PATH] [--ref PATH] --root PROJECT FILE_OR_DIRECTORY...
// Each is renamed in its directory, moved into a new directory and moved one up. At each relative import path of a file it also asks
// for prepareRename and rename, as an editor that asks before it renames files and as one that doesn't.
import { readdirSync, readFileSync, statSync } from "node:fs";
import { basename, dirname, join, resolve } from "node:path";
import { pathToFileURL } from "node:url";
import { canonical, capabilities, Client } from "./client.mjs";

const options = { tsb: "build/tsb", ref: `${process.env.HOME}/ref/tsc/node_modules/.bin/tsc`, root: "." };
const paths = [];
for (let i = 2; i < process.argv.length; i++) {
    if (process.argv[i].startsWith("--")) options[process.argv[i].slice(2)] = process.argv[++i];
    else paths.push(resolve(process.argv[i]));
}
const root = resolve(options.root), uri = path => pathToFileURL(path).href;
const isSource = path => /\.[cm]?[jt]sx?$/.test(path);
const opened = paths.find(p => statSync(p).isFile()) ?? join(root, readdirSync(root).find(isSource));

/** The reference goes through files in no fixed order. */
const sorted = answer => {
    const changes = answer?.result?.documentChanges ?? answer?.documentChanges;
    changes?.sort((a, b) => canonical(a) < canonical(b) ? -1 : 1);
    return canonical(answer);
};

function* questions() {
    for (const path of paths) {
        const [stem, ...extensions] = basename(path).split("."), end = extensions.map(e => "." + e).join(""), directory = dirname(path);
        for (const to of [join(directory, stem + "Renamed" + end), join(directory, "moved", basename(path)), join(dirname(directory), basename(path)), join(directory, stem, "index" + end)]) {
            yield ["workspace/willRenameFiles", { files: [{ oldUri: uri(path), newUri: uri(to) }] }];
        }
        if (!isSource(path) || !statSync(path).isFile()) continue;
        const lines = readFileSync(path, "utf8").split("\n");
        for (const [line, text] of lines.entries()) {
            for (const m of text.matchAll(/["'](\.[^"']*)["']/g)) {
                const at = { textDocument: { uri: uri(path) }, position: { line, character: m.index + 2 } };
                yield ["textDocument/prepareRename", at];
                for (const newName of ["other", "other.js", "other.ts", "other.css"]) yield ["textDocument/rename", { ...at, newName }];
            }
        }
    }
}

let same = 0, different = 0;
for (const workspace of [
    { workspaceEdit: { documentChanges: true, resourceOperations: ["rename"] } },
    { workspaceEdit: { documentChanges: true, resourceOperations: ["rename"] }, fileOperations: { willRename: true } },
    {},
]) {
    const clients = [options.tsb, options.ref].map(path => new Client(path, ["--lsp", "--stdio"], root));
    for (const c of clients) {
        await c.initialize(root, { capabilities: { ...capabilities, workspace } });
        for (const file of new Set([opened, ...paths.filter(p => isSource(p) && statSync(p).isFile())])) c.open(file, readFileSync(file, "utf8"));
    }
    for (const [method, params] of questions()) {
        const [tsb, ref] = await Promise.all(clients.map(c => c.request(method, params).then(sorted, e => "error: " + e.message)));
        if (tsb === ref) { same++; continue; }
        different++;
        let at = 0;
        while (tsb[at] === ref[at]) at++;
        const near = text => text.slice(Math.max(0, at - 160), at + 240);
        console.log(`${method} ${JSON.stringify(params)}\n  tsb ${near(tsb)}\n  ref ${near(ref)}`);
    }
    await Promise.all(clients.map(c => c.close()));
}
console.log(`${same} same, ${different} different`);
process.exit(different ? 1 : 0);
