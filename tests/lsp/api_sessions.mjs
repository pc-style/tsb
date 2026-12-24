// Opens connections for the API with `custom/initializeAPISession`, as an editor's extension does, and compares what they answer in tsb and
// in the reference while the user edits, opens and closes files, and files change on the disk.
//   node tests/lsp/api_sessions.mjs [--tsb PATH] [--ref PATH] [--only STEP] [--seeds 1,2,3] [--steps 20] [--pause 400] [--print]
// STEP is one of the functions of `steps` below. `random` runs only with --seeds. --print shows the answers of tsb alone.
// Prints the lines that differ, and ends with 1 if there are any. Not compared: how the server ends (COMPATIBILITY.md) and the mode of the
// socket (PROGRESS.md). When the reference lists a project without a program, a random run stops there with "project has no program".
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, statSync, unlinkSync, writeFileSync } from "node:fs";
import { connect } from "node:net";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { pathToFileURL } from "node:url";
import { capabilities, Client, uriOf } from "./client.mjs";

const packages = `${process.env.HOME}/ref/tsc/node_modules`;
const { API } = await import(pathToFileURL(`${packages}/typescript/dist/api/async/api.js`));
const options = { tsb: "build/tsb", ref: `${packages}/@typescript/typescript-linux-x64/lib/tsc`, only: "", seeds: "", steps: "20", pause: "400", print: false };
for (let i = 2; i < process.argv.length; i++) {
    const name = process.argv[i].slice(2);
    if (!(name in options)) throw new Error(`unknown option ${process.argv[i]}`);
    options[name] = name === "print" ? true : process.argv[++i];
}

const root = mkdtempSync(join(tmpdir(), "sessions-"));
const [A, B, NEW] = ["a", "b", "new"].map(name => `${root}/app/${name}.ts`), L = `${root}/lib/l.ts`, X = `${root}/loose/x.ts`;
const APP = `${root}/app/tsconfig.json`, LIB = `${root}/lib/tsconfig.json`, LOOSE = `${root}/loose/tsconfig.json`;
const config = JSON.stringify({
    compilerOptions: { strict: true, target: "esnext", module: "esnext", moduleResolution: "bundler", types: [], noEmit: true }, include: ["**/*.ts"],
});
const usesB = "import { b } from './b';\nexport const a: string = b;\n";

function writeFiles() {
    rmSync(root, { recursive: true, force: true });
    const files = { [APP]: config, [A]: usesB, [B]: "export const b = 'disk';\n", [LIB]: config, [L]: "export const l: number = 1;\n", [X]: "export const x = 1;\n" };
    for (const [name, text] of Object.entries(files)) {
        mkdirSync(dirname(name), { recursive: true });
        writeFileSync(name, text);
    }
}

const wait = ms => new Promise(done => setTimeout(done, ms));
/** The reference prepares imports in the background after an edit, which the next snapshot shows. */
const settle = () => wait(Number(options.pause));

/** One run of a step with one server. `lines` has what it answered. */
class Run {
    constructor(program, step) {
        this.program = program;
        this.step = step;
        this.lines = [];
        this.handles = new Map();
    }

    say(what, value) {
        const text = typeof value === "string" ? value : JSON.stringify(value);
        // Go's JSON package has two words for the same error, and picks one for each process.
        this.lines.push(`${this.step} | ${what}: ${text}`.replaceAll(root, "").replaceAll("json: unable to unmarshal", "json: cannot unmarshal")
            .replaceAll(/typescript-api-[\w-]+/g, "typescript-api-*"));
    }

    async start() {
        this.client = new Client(this.program, ["--lsp", "--stdio"], root);
        await this.client.initialize(root, { capabilities });
        return this.client;
    }

    /** Asks the language server for a connection. */
    async request(params = {}) {
        const answer = await this.client.request("custom/initializeAPISession", params);
        this.say("initializeAPISession", answer);
        return answer.result;
    }

    attach({ pipe }) {
        const api = new API({ pipe }), ask = api.client.apiRequest.bind(api.client);
        api.client.apiRequest = async (method, params) => {
            try {
                const answer = await ask(method, params);
                if (/napshot|release/.test(method)) this.say(method, this.tidy(answer));
                return answer;
            } catch (e) {
                this.say(`${method} failed`, e.message);
                throw e;
            }
        };
        return api;
    }

    async open() { return this.attach(await this.request()); }

    /** Each server chooses its own numbers, so they count in the order in which each project gets them. The reference lists projects and files in random order. */
    number(kind, handle) {
        if (!this.handles.has(kind)) this.handles.set(kind, []);
        const known = this.handles.get(kind);
        if (!known.includes(handle)) known.push(handle);
        return known.indexOf(handle) + 1;
    }

    tidy(answer) {
        if (answer === undefined || answer === null) return null;
        return JSON.parse(JSON.stringify(answer, (key, value) => {
            if (key === "snapshot") return this.number("snapshot", value);
            if (key === "parsedCommandLine" || key === "compilerOptions" || key === "options") return undefined;
            if (key === "projects" && Array.isArray(value)) return value.map(p => ({ ...p, handle: this.number(p.id, p.handle) })).sort((a, b) => a.id < b.id ? -1 : 1);
            if (key === "changedProjects" && value) return Object.fromEntries(Object.entries(value).sort());
            // tsb has the library files in itself.
            if (/^(changedFiles|deletedFiles|removedProjects)$/.test(key) && value) return value.map(name => name.replace(`${dirname(options.ref)}/`, "bundled:///libs/")).sort();
            return value;
        }));
    }

    /** The texts and errors that each project of a snapshot has. */
    async look(what, snapshot) {
        for (const p of snapshot.getProjects()) {
            const texts = {};
            for (const name of [...await p.program.getSourceFileNames()].sort()) {
                if (name.startsWith(root)) texts[name] = (await p.program.getSourceFile(name))?.text;
            }
            const errors = (await p.program.getSemanticDiagnostics()).map(d => `${d.code} ${d.text}`);
            this.say(`${what} ${p.configFileName ?? p.id}`, [texts, errors]);
        }
    }

    async attempt(action) {
        try {
            return await action();
        } catch (e) {
            this.say("threw", e.message);
        }
    }

    edit(file, version, text) { this.client.notify("textDocument/didChange", { textDocument: { uri: uriOf(file), version }, contentChanges: [{ text }] }); }
    close(file) { this.client.notify("textDocument/didClose", { textDocument: { uri: uriOf(file) } }); }
    changed(file, type) { this.client.notify("workspace/didChangeWatchedFiles", { changes: [{ uri: uriOf(file), type }] }); }
    hover(file, line, character) { return this.client.request("textDocument/hover", { textDocument: { uri: uriOf(file) }, position: { line, character } }); }
}

const steps = {
    /** The texts that the first session sees while the user edits. A snapshot that the session makes itself has those of the disk. */
    async edits(run) {
        const client = await run.start();
        client.open(B, "export const b = 1;\n");
        const session = await run.request(), directory = dirname(session.pipe);
        run.say("mode of the directory", (statSync(directory).mode & 0o777).toString(8));
        const api = run.attach(session);
        const s1 = await api.getCurrentLanguageServerSnapshot();
        run.say("the socket is still there", existsSync(directory));
        await run.look("s1", s1);
        await run.look("of the disk", await api.createSnapshot({ openProjects: [APP] }));
        run.edit(B, 2, "export const b = 'two';\nexport const c = 2;\n");
        await settle();
        const s2 = await api.getCurrentLanguageServerSnapshot(undefined, s1);
        await run.look("s2", s2);
        await run.look("s1 again", s1);
        await run.look("s3", await api.getCurrentLanguageServerSnapshot(undefined, s2));
        client.open(A, "import { c } from './b';\nexport const a: string = c;\n");
        await settle();
        const s4 = await api.getCurrentLanguageServerSnapshot(undefined, s2);
        await run.look("s4", s4);
        run.close(B);
        await settle();
        const s5 = await api.getCurrentLanguageServerSnapshot(undefined, s4);
        await run.look("s5", s5);
        writeFileSync(B, "export const b = 'new';\nexport const c = 'new';\n");
        run.changed(B, 2);
        await settle();
        await run.look("s6", await api.getCurrentLanguageServerSnapshot(undefined, s5));
        await api.close();
        run.say("hover after", (await run.hover(A, 1, 14)).result?.contents);
    },

    /** Which of several edits a snapshot has. */
    async twice(run) {
        const client = await run.start();
        client.open(B, "export const b = 1;\n");
        client.open(A, usesB);
        const api = await run.open();
        await settle();
        let last = await api.getCurrentLanguageServerSnapshot(), n = 1;
        const next = async (what, changes) => {
            await settle();
            last = await api.getCurrentLanguageServerSnapshot(changes, last);
            await run.look(what, last);
        };
        const edit = () => { n++; run.edit(B, n, `export const b = ${n % 2 ? "'t'" : n};\n`); };
        for (const what of ["first", "second", "third"]) {
            edit();
            for (const again of ["", " again", " and again"]) await next(what + again);
        }
        edit();
        await run.hover(A, 1, 14);
        await next("asked by the user");
        edit();
        await next("ensured all", { ensurePrograms: true });
        edit();
        run.edit(A, ++n, "import { b } from './b';\nexport const a: number = b;\n");
        await next("two files");
        await next("two files again");
        edit();
        await next("opened again", { openProjects: [APP] });
    },

    /** Files that aren't on the disk, that no project has, or that another project has, and file systems on top of the user's files. */
    async files(run) {
        const client = await run.start();
        client.open(NEW, "export const n: string = 1;\n");
        const api = await run.open();
        let last = await api.getCurrentLanguageServerSnapshot();
        await run.look("unsaved", last);
        const next = async what => {
            await settle();
            last = await api.getCurrentLanguageServerSnapshot(undefined, last);
            await run.look(what, last);
        };
        client.open(`${root}/app/odd.txt`, "const t: string = 1;\n", "typescript");
        await next("text as typescript");
        client.open(X, "export const x: string = 1;\n");
        await next("loose");
        client.open(L, "export const l: number = '';\n");
        await next("lib");
        run.close(L);
        await next("lib closed");
        run.close(NEW);
        await next("unsaved closed");
        run.close(X);
        await next("loose closed");
        client.open(A, "export const a = 1;\n");
        await next("a opened");
        await run.look("updated", await api.updateSnapshot(last, { closeFiles: [A], openProjects: [LIB] }));
        const layer = { kind: "layer", files: { [A]: "export const a = 'layer';\n" } };
        await run.look("layer", await api.updateSnapshot(last, { fileSystem: layer, ensurePrograms: true }));
        await run.look("of snapshot", await api.createSnapshot({ openFiles: [A], fileSystem: { kind: "snapshot", snapshot: last.id } }));
    },

    /** What a session may open and close in the editor's state, and what another session sees of it. */
    async changes(run) {
        const client = await run.start();
        client.open(B, "export const b = 1;\n");
        const api = await run.open();
        const get = (changes, base) => run.attempt(() => api.getCurrentLanguageServerSnapshot(changes, base));
        const s1 = await get(), s2 = await get({ openProjects: [LIB] }, s1);
        await run.look("s2", s2);
        await get({ openProjects: [LIB] }, s2);
        await get({ openFiles: [X] }, s2);
        await get({ closeFiles: [X, B] });
        await get({ closeProjects: [APP] });
        await run.look("s3", await get({ createPrograms: [{ rootFiles: [B], options: { types: [], strict: true } }] }));
        await get({ openProjects: [`${root}/none.json`] });
        await get({ removePrograms: ["/dev/null/synthetic/99"] });
        await run.look("s4", await get({ closeProjects: [LIB] }));
        await get({ openProjects: [LIB] });
        const other = await run.open();
        await run.look("other", await other.getCurrentLanguageServerSnapshot());
        await run.attempt(() => other.getCurrentLanguageServerSnapshot({ closeProjects: [LIB] }));
        await api.close();
        await wait(300);
        await other.getCurrentLanguageServerSnapshot();
        await other.close();
    },

    /** The end of the server while a client is connected, another hasn't said anything, and a third never came. */
    async ends(run) {
        const client = await run.start();
        client.open(B, "export const b = 1;\n");
        const never = await run.request(), api = await run.open();
        await api.getCurrentLanguageServerSnapshot();
        const socket = connect((await run.request()).pipe);
        let ended = false;
        socket.on("close", () => { ended = true; }).on("error", () => {});
        await wait(200);
        await client.close();
        await wait(300);
        run.say("ended", ended);
        run.say("the unused socket is still there", existsSync(never.pipe));
        const answer = api.getCurrentLanguageServerSnapshot().then(() => "an answer", e => e.message);
        run.say("a request after that", await Promise.race([answer, wait(2000).then(() => "nothing")]));
    },

    /** The end of the server's input. */
    async killed(run) {
        const client = await run.start();
        client.open(B, "export const b = 1;\n");
        const socket = connect((await run.request()).pipe);
        let ended = false;
        socket.on("close", () => { ended = true; }).on("error", () => {});
        await wait(200);
        client.process.stdin.end();
        run.say("the server ends", await Promise.race([client.exited.then(() => true), wait(3000).then(() => false)]));
        await wait(300);
        run.say("ended", ended);
    },

    /** The end of the server's input while a client doesn't read its answer, and while one doesn't answer a question. */
    async unread(run) {
        const send = (socket, id, method, params) => {
            const body = JSON.stringify({ jsonrpc: "2.0", id, method, params });
            socket.write(`Content-Length: ${Buffer.byteLength(body)}\r\n\r\n${body}`);
        };
        const ask = { compilerOptions: { module: 99, moduleResolution: 100 }, resolveModuleNameCallback: "never" };
        const clients = {
            answer: socket => { socket.pause(); send(socket, 1, "echo", "x".repeat(4 << 20)); },
            question: socket => {
                socket.on("data", data => { if (String(data).includes('"id":1,')) send(socket, 2, "resolveModuleName", { resolver: 1, moduleName: "m", containingDirectory: root }); });
                send(socket, 1, "createModuleResolver", ask);
            },
        };
        for (const [name, talk] of Object.entries(clients)) {
            const client = await run.start(), socket = connect((await run.request()).pipe);
            socket.on("error", () => {});
            talk(socket);
            await wait(1000);
            client.process.stdin.end();
            run.say(name, await Promise.race([client.exited.then(() => "the server ends"), wait(3000).then(() => "the server waits")]));
            client.process.kill("SIGKILL");
            socket.destroy();
        }
    },

    /** Names for the socket, wrong parameters, and a client that doesn't speak the protocol. */
    async pipes(run) {
        await run.start();
        const pipe = `${root}/pipe`;
        for (const params of [{ pipe }, { pipe }, { pipe: `${root}/${"x".repeat(120)}` }, { pipe: `${root}/no/such` }, { pipe: "" }, undefined, { pipe: 1 }, { pipe: null }, []]) await run.request(params);
        const socket = connect(`${pipe}/socket`);
        await wait(200);
        run.say("the socket is still there", existsSync(pipe));
        socket.write("nonsense\r\n\r\n");
        await wait(200);
        socket.destroy();
    },

    /** More sessions than one call of `poll` takes in tsb. */
    async many(run) {
        const client = await run.start();
        client.open(B, "export const b = 1;\n");
        const sessions = [];
        for (let i = 0; i < 20; i++) sessions.push(await run.open());
        const snapshots = await Promise.all(sessions.map(s => s.getCurrentLanguageServerSnapshot()));
        run.say("projects", snapshots.map(s => s.getProjects().length));
        for (const s of sessions.slice(3)) await s.close();
        await wait(200);
        await run.look("after most have ended", await sessions[1].getCurrentLanguageServerSnapshot());
    },
};

/** Random edits, changes on the disk, questions of the user, and requests of two sessions. */
async function random(run, seed) {
    let state = seed * 7919 + 1;
    const pick = list => {
        state = (state * 1103515245 + 12345) % 2147483648;
        return list[Math.floor(state / 65536) % list.length];
    };
    const texts = {
        [A]: [usesB, "import { b } from './b';\nimport { n } from './new';\nexport const a: number = b;\n", "export const a = 1;\n"],
        [B]: ["export const b = 1;\n", "export const b = 't';\n", "import { l } from '../lib/l';\nexport const b = l;\n"],
        [L]: ["export const l: number = '';\n", "export const l = 'l';\n"],
        [X]: ["export const x: string = 1;\n", "import { b } from '../app/b';\nexport const x: string = b;\n"],
        [NEW]: ["export const n = 1;\n", "export const n: string = 1;\n"],
    };
    const client = await run.start(), versions = new Map([[B, 1]]);
    client.open(B, texts[B][0]);
    const sessions = [await run.open(), await run.open()], last = [];
    const actions = {
        edit() {
            const file = pick([...versions.keys()]), text = pick(texts[file]);
            versions.set(file, versions.get(file) + 1);
            run.edit(file, versions.get(file), text);
            return [file, text];
        },
        open() {
            const closed = Object.keys(texts).filter(f => !versions.has(f));
            if (closed.length === 0) return "nothing";
            const file = pick(closed), text = pick(texts[file]);
            client.open(file, text);
            versions.set(file, 1);
            return [file, text];
        },
        close() {
            if (versions.size < 2) return "nothing";
            const file = pick([...versions.keys()]);
            versions.delete(file);
            run.close(file);
            return file;
        },
        disk() {
            const file = pick(Object.keys(texts)), was = existsSync(file), goes = was && pick([false, false, true]);
            if (goes) unlinkSync(file); else writeFileSync(file, pick(texts[file]));
            run.changed(file, goes ? 3 : was ? 2 : 1);
            return [file, goes ? "goes" : was ? "changes" : "comes"];
        },
        config() {
            const was = existsSync(LOOSE);
            if (was) unlinkSync(LOOSE); else writeFileSync(LOOSE, readFileSync(LIB));
            run.changed(LOOSE, was ? 3 : 1);
            return was ? "goes" : "comes";
        },
        async symbols() {
            await client.request("workspace/symbol", { query: "b" });
            return "";
        },
        async hover() {
            const file = pick([...versions.keys()]);
            await run.hover(file, 0, 14);
            return file;
        },
    };
    const requests = [
        undefined, undefined, undefined, { ensurePrograms: true }, { openProjects: [LIB] }, { openProjects: [APP] }, { closeProjects: [LIB] },
        { openFiles: [X] }, { closeFiles: [X] }, { createPrograms: [{ rootFiles: [B], options: { types: [] } }] },
    ];
    for (let i = 0; i < Number(options.steps); i++) {
        const action = pick(["edit", "edit", "edit", "open", "open", "close", "disk", "hover", "hover", "config", "symbols"]);
        run.say(`${i} ${action}`, await actions[action]());
        await settle();
        if (!pick([true, true, false])) continue;
        const who = pick([0, 0, 1]), changes = pick(requests);
        run.say(`${i} session ${who}`, changes ?? "asks");
        const snapshot = await run.attempt(() => sessions[who].getCurrentLanguageServerSnapshot(changes, last[who]));
        if (snapshot) {
            last[who] = snapshot;
            await run.look(i, snapshot);
        }
        await settle();
    }
}

async function answers(program, name, step) {
    writeFiles();
    const run = new Run(program, name), limit = 60000 + Number(options.steps) * 5000;
    await Promise.race([step(run).catch(e => run.say("stopped", e.message)), wait(limit).then(() => run.say("stopped", "no answer in time"))]);
    await run.client?.close();
    return run.lines;
}

const chosen = Object.entries(steps).filter(([name]) => options.only ? options.only.split(",").includes(name) : true);
for (const seed of options.seeds.split(",").filter(Boolean)) chosen.push([`random ${seed}`, run => random(run, Number(seed))]);
if (options.only && !options.seeds && chosen.length === 0) throw new Error(`no such step: ${options.only}`);
let wrong = 0;
for (const [name, step] of chosen) {
    const ours = await answers(resolve(options.tsb), name, step);
    if (options.print) {
        console.log(ours.join("\n"));
        continue;
    }
    const theirs = await answers(options.ref, name, step);
    let different = 0;
    for (let i = 0; i < Math.max(ours.length, theirs.length); i++) {
        if (ours[i] === theirs[i]) continue;
        different++;
        console.log(`reference: ${theirs[i] ?? "nothing"}\ntsb:       ${ours[i] ?? "nothing"}`);
    }
    console.log(`${name}: ${different} of ${theirs.length} lines differ`);
    wrong += different;
}
rmSync(root, { recursive: true, force: true });
process.exit(wrong > 0 ? 1 : 0);
