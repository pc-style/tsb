// A copy of a project that a script edits, on disk and in an editor. Each edit is a step, plain data, and does nothing when its file
// or line isn't there, so that any part of a list of steps can run without the others.
//   { do: "open", file, language }                     opens a file with its text on disk, in the language of its name if none is given
//   { do: "new", file, text, language }                opens a file that isn't on disk
//   { do: "close", file }                              closes it without saving
//   { do: "save", file }
//   { do: "type", file, at, remove, insert, disk }     removes characters and inserts others, in the editor if the file is open there
//                                                      and `disk` isn't set, or else on disk
//   { do: "undo", file }                               takes back the last change in the editor
//   { do: "set", file, key: ["a", "b"], value }        changes a property of a JSON file, or removes it when there is no value
//   { do: "write", file, text }                        creates a file on disk, or replaces its text
//   { do: "delete", file }                             deletes a file or a folder on disk, and closes what is open of it
//   { do: "rename", file, to }                         renames a file or a folder on disk, and in the editor
// `at` is { line, text, character }: a line by its number and its text. If it has moved, the nearest line with that text counts.
import { copyFileSync, existsSync, lstatSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, readlinkSync, realpathSync, renameSync, rmSync, statSync, symlinkSync, unlinkSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { basename, dirname, join, relative, resolve } from "node:path";
import { uriOf } from "./client.mjs";

const isFile = path => existsSync(path) && statSync(path).isFile();
const isIn = (path, directory) => path === directory || path.startsWith(directory + "/");

/** Where each line starts. */
function starts(text) {
    const out = [0];
    for (const m of text.matchAll(/\r\n|\r|\n/g)) out.push(m.index + m[0].length);
    return out;
}

function positionOf(text, offset) {
    const all = starts(text);
    let line = all.length - 1;
    while (all[line] > offset) line--;
    return { line, character: offset - all[line] };
}

/** JSON without the comments and trailing commas that a tsconfig.json may have. */
const plainJson = text => text.replace(/("(?:\\.|[^"\\])*")|\/\/.*|\/\*[^]*?\*\//g, "$1").replace(/("(?:\\.|[^"\\])*")|,(?=\s*[}\]])/g, "$1");

/** The smallest range that differs, without cutting a surrogate pair. */
function difference(from, to) {
    const isLow = (text, i) => (text.charCodeAt(i) & 0xfc00) === 0xdc00;
    let start = 0, end = 0;
    while (start < from.length && start < to.length && from[start] === to[start]) start++;
    if (start > 0 && (isLow(from, start) || isLow(to, start))) start--;
    while (end < from.length - start && end < to.length - start && from[from.length - 1 - end] === to[to.length - 1 - end]) end++;
    if (end > 0 && isLow(from, from.length - end)) end--;
    return { start, end: from.length - end, text: to.slice(start, to.length - end) };
}

export class Workspace {
    /** Copies the repository that has the project. Packages stay where they are, and `node_modules` has links to them. */
    constructor(project) {
        this.source = resolve(project);
        while (!existsSync(join(this.source, ".git")) && dirname(this.source) !== "/") this.source = dirname(this.source);
        if (!existsSync(join(this.source, ".git"))) this.source = resolve(project);
        this.directory = realpathSync(mkdtempSync(join(tmpdir(), "edits-")));
        this.copy = join(this.directory, basename(this.source));
        this.root = join(this.copy, relative(this.source, resolve(project)));
        this.copyInto(this.source, this.copy);
        /** The open documents by path, in the order in which they were opened: `{ text, version, past }`. */
        this.open = new Map();
        /** Top-level paths of the copy that a step has changed on disk. */
        this.touched = new Set();
    }

    copyInto(from, to, packages = false) {
        mkdirSync(to, { recursive: true });
        for (const entry of readdirSync(from, { withFileTypes: true })) {
            const [source, target] = [join(from, entry.name), join(to, entry.name)];
            if (entry.name === ".git") continue;
            if (entry.name === "node_modules" || packages && entry.name.startsWith("@") && entry.isDirectory()) this.copyInto(source, target, true);
            else if (packages) {
                if (!existsSync(source)) continue;
                const real = realpathSync(source), own = isIn(real, this.source) && !real.includes("/node_modules/");
                symlinkSync(own ? join(this.copy, relative(this.source, real)) : real, target);
            } else if (entry.isSymbolicLink()) symlinkSync(readlinkSync(source), target);
            else if (entry.isDirectory()) this.copyInto(source, target);
            else if (entry.isFile()) copyFileSync(source, target);
        }
    }

    /** Brings back the project as it was, with nothing open. */
    reset() {
        this.open.clear();
        const all = [...this.touched].sort();
        for (const path of all) rmSync(path, { recursive: true, force: true });
        for (const path of all) {
            const source = join(this.source, relative(this.copy, path));
            if (existsSync(path) || !existsSync(source)) continue;
            if (lstatSync(source).isDirectory()) this.copyInto(source, path);
            else { mkdirSync(dirname(path), { recursive: true }); copyFileSync(source, path); }
        }
        this.touched.clear();
    }

    remove() { rmSync(this.directory, { recursive: true, force: true }); }

    path(file) { return join(this.root, file); }

    /** What a compiler sees: the text in the editor, or else on disk. */
    text(file) {
        const path = this.path(file);
        return this.open.get(path)?.text ?? (isFile(path) ? readFileSync(path, "utf8") : undefined);
    }

    exists(file) { return this.open.has(this.path(file)) || existsSync(this.path(file)); }
    isOpen(file) { return this.open.has(this.path(file)); }

    /** The offset of a place, or undefined when the text has no such line. */
    find(text, { line, text: wanted, character }) {
        const all = starts(text), lineText = i => text.slice(all[i], all[i + 1] ?? text.length).replace(/[\r\n]+$/, "");
        let best;
        for (let i = 0; i < all.length; i++) {
            if (lineText(i) === wanted && (best === undefined || Math.abs(i - line) < Math.abs(best - line))) best = i;
        }
        return best === undefined ? undefined : all[best] + Math.min(character, wanted.length);
    }

    /** The current position of a place of a step. */
    position(file, at) {
        const text = this.text(file), offset = text === undefined ? undefined : this.find(text, at);
        return offset === undefined ? undefined : positionOf(text, offset);
    }

    /** The first folder that doesn't exist yet on the way to a path, which goes away with it. */
    touch(path) {
        let top = path;
        while (!existsSync(dirname(top))) top = dirname(top);
        this.touched.add(top);
    }

    writeDisk(path, text) {
        this.touch(path);
        const type = existsSync(path) ? 2 : 1;
        mkdirSync(dirname(path), { recursive: true });
        // A file of the original that a link leads to stays as it is.
        if (type === 2 && realpathSync(path) !== path && !isIn(realpathSync(path), this.copy)) return [];
        writeFileSync(path, text);
        return [this.changed([path, type])];
    }

    changed(...events) {
        return { method: "workspace/didChangeWatchedFiles", params: { changes: events.map(([path, type]) => ({ uri: uriOf(path), type })) } };
    }

    openDocument(path, text, languageId = languageOf(path)) {
        const document = { text, version: 1, past: [], languageId };
        this.open.set(path, document);
        return didOpen(path, document);
    }

    closeDocument(path) {
        this.open.delete(path);
        return { method: "textDocument/didClose", params: { textDocument: { uri: uriOf(path) } } };
    }

    edit(path, text, remember = true) {
        const document = this.open.get(path);
        if (document.text === text) return [];
        const change = difference(document.text, text);
        const range = { start: positionOf(document.text, change.start), end: positionOf(document.text, change.end) };
        if (remember) document.past.push(document.text);
        document.text = text;
        return [{ method: "textDocument/didChange", params: { textDocument: { uri: uriOf(path), version: ++document.version }, contentChanges: [{ range, text: change.text }] } }];
    }

    /** Does a step, and returns the messages with which an editor tells a server. */
    apply(step) {
        const path = this.path(step.file), document = this.open.get(path);
        const replace = text => document && !step.disk ? this.edit(path, text) : this.writeDisk(path, text);
        switch (step.do) {
            case "open": return document || !isFile(path) ? [] : [this.openDocument(path, readFileSync(path, "utf8"), step.language)];
            case "new": {
                if (document || existsSync(path)) return [];
                // An editor's "New File" makes the file, opens it, and reports it on disk later.
                const events = step.onDisk ? this.writeDisk(path, step.text) : [];
                return [this.openDocument(path, step.text, step.language), ...events];
            }
            case "close": return document ? [this.closeDocument(path)] : [];
            case "save": return document ? [{ method: "textDocument/didSave", params: { textDocument: { uri: uriOf(path) } } }, ...this.writeDisk(path, document.text)] : [];
            case "type": {
                const text = document && !step.disk ? document.text : isFile(path) ? readFileSync(path, "utf8") : undefined;
                const offset = text === undefined ? undefined : this.find(text, step.at);
                return offset === undefined ? [] : replace(text.slice(0, offset) + step.insert + text.slice(offset + step.remove));
            }
            case "undo": return document?.past.length ? this.edit(path, document.past.pop(), false) : [];
            case "set": {
                let json;
                try { json = JSON.parse(plainJson(this.text(step.file))); } catch { return []; }
                let at = json;
                for (const key of step.key.slice(0, -1)) at = at[key] ??= {};
                if (step.value === undefined) delete at[step.key.at(-1)]; else at[step.key.at(-1)] = step.value;
                return replace(JSON.stringify(json, undefined, 2) + "\n");
            }
            case "write": return existsSync(path) && !isFile(path) ? [] : this.writeDisk(path, step.text);
            case "delete": {
                if (!existsSync(path)) return [];
                const out = [...this.open.keys()].filter(p => isIn(p, path)).map(p => this.closeDocument(p));
                this.touched.add(path);
                rmSync(path, { recursive: true });
                return [...out, this.changed([path, 3])];
            }
            case "rename": {
                const to = this.path(step.to);
                if (!existsSync(path) || existsSync(to) || isIn(to, path) || [...this.open.keys()].some(p => isIn(p, to))) return [];
                const moved = [...this.open].filter(([p]) => isIn(p, path)), out = moved.map(([p]) => this.closeDocument(p));
                this.touched.add(path);
                this.touch(to);
                mkdirSync(dirname(to), { recursive: true });
                renameSync(path, to);
                for (const [p, { text }] of moved) out.push(this.openDocument(to + p.slice(path.length), text));
                return [...out, this.changed([path, 3], [to, 1])];
            }
        }
        throw new Error(`no such step: ${step.do}`);
    }

    /** Opens in a new server what is open. */
    openAll() { return [...this.open].map(([path, document]) => didOpen(path, document)); }
}

const languageOf = path => path.endsWith(".json") ? "json" : (/\.[cm]?jsx?$/.test(path) ? "javascript" : "typescript") + (path.endsWith("x") ? "react" : "");
const didOpen = (path, { text, version, languageId }) => ({ method: "textDocument/didOpen", params: { textDocument: { uri: uriOf(path), languageId, version, text } } });
