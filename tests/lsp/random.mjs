// Edits a copy of a real project at random, and asks tsb and the reference the same questions after each edit. It also asks a tsb that
// has just started with the same files, which finds answers that are out of date even when the reference makes the same mistake.
//   node tests/lsp/random.mjs [--tsb PATH] [--ref PATH] [--seed 1] [--runs 1] [--steps 60] [--out DIR] PROJECT
//   node tests/lsp/random.mjs [--refs 3] [--full] [--keep] --replay FINDING.json...
// PROJECT is a directory with a tsconfig.json, or "solution" for the projects of solution.mjs, which refer to each other.
// The seed decides everything, and --steps counts edits. --profile text, mixed or disk chooses what kinds of edits a run has. --edits
// and --ask take lists of kinds from random_steps.mjs and questions.mjs, and --skip has edits and questions to leave out.
// A run notes the first difference of each kind and shrinks --most of them (3), because one cause often changes many answers. It
// writes the steps that are left to a file in --out, for --replay. --full shows whole answers, and --keep leaves the edited copy.
// tsb only hears of changes on disk that it asked the editor to watch, or of all with --all-events. Before some questions, --cancel
// percent of them (20), the running servers get the same question and are told after a while to stop; before as many edits they get a
// question that nobody waits for. What a difference can be:
//   wrong        a new tsb answers something else than a new reference, or every tsb something else than every reference
//   stale        the running tsb answers something else than a new one and than the running reference
//   crash        a process of tsb ends while it works on the answer, whatever the reference says
//   stale-both   the running servers agree, and so do the new ones. Questions that go through several projects and the errors in config
//                files aren't reported here, because every project that an earlier question has loaded counts.
// Not reported: `reference`, when only the running reference differs from a new one; and `undecided`, when several sessions of the
// reference don't agree, because the order in which it goes through files is random, when only the reference needs longer than
// --timeout seconds (60), or when a question that goes through several projects gets the same answer from both once they have brought all
// projects up to date; and `left out`, when tsb writes that a part of its answer isn't there yet.
import { execFileSync } from "node:child_process";
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { basename, dirname, join, resolve } from "node:path";
import { canonical, capabilities as base, Client, uriOf } from "./client.mjs";
import { compareAnswers, followUps, questions, supported } from "./questions.mjs";
import { Steps } from "./random_steps.mjs";
import { Workspace } from "./workspace.mjs";

const options = { tsb: "build/tsb", ref: `${process.env.HOME}/ref/tsc/node_modules/@typescript/typescript-linux-x64/lib/tsc`, seed: "1", runs: "1", steps: "60", most: "3", refs: "3", cancel: "20", out: join(tmpdir(), "lsp-findings"), profile: "", edits: "", ask: "", skip: "", width: "300", timeout: "60" };
const flags = new Set(), names = [];
for (let i = 2; i < process.argv.length; i++) {
    const a = process.argv[i];
    if (["--replay", "--full", "--keep", "--all-events"].includes(a)) flags.add(a);
    else if (a.startsWith("--")) options[a.slice(2)] = process.argv[++i];
    else names.push(a);
}

const table = questions({ tabSize: 4, insertSpaces: true });
/** Not a request, but the diagnostics of config files that a server sends by itself, after a request that needs the program. */
table.published = table.documentSymbol;
const capabilities = {
    ...base,
    workspace: { didChangeWatchedFiles: { dynamicRegistration: true, relativePatternSupport: true }, workspaceEdit: { documentChanges: true, resourceOperations: ["create", "rename", "delete"] }, fileOperations: { willRename: true } },
};
/** Type packages for JavaScript files come from the network, and tsb doesn't fetch them. */
const preferences = {
    disableAutomaticTypeAcquisition: true,
    includeInlayParameterNameHints: "all", includeInlayFunctionParameterTypeHints: true, includeInlayVariableTypeHints: true,
    includeInlayPropertyDeclarationTypeHints: true, includeInlayFunctionLikeReturnTypeHints: true, includeInlayEnumMemberValueHints: true,
    referencesCodeLensEnabled: true, referencesCodeLensShowOnAllFunctions: true, implementationsCodeLensEnabled: true,
    implementationsCodeLensShowOnInterfaceMethods: true, implementationsCodeLensShowOnAllClassMethods: true,
};

/** A glob of the protocol as a regular expression. */
const globPattern = glob => new RegExp("^" + glob.replace(/\*\*\/|\*\*|\*|\?|\{|\}|,|[.+^$()|[\]\\]/g, c =>
    ({ "**/": "(?:.*/)?", "**": ".*", "*": "[^/]*", "?": "[^/]", "{": "(?:", "}": ")", ",": "|" })[c] ?? "\\" + c) + "$");

class Server {
    constructor(command, workspace) {
        this.workspace = workspace;
        this.isOurs = command === options.tsb;
        this.client = new Client(resolve(command), ["--lsp", "--stdio"], workspace.root);
    }
    async start() {
        await this.client.initialize(this.workspace.root, { capabilities, initializationOptions: { userPreferences: preferences } });
        const opened = this.workspace.openAll();
        this.tell(opened);
        // The reference picks the projects to search by programs that can be older than files opened later. A question about each file
        // brings them up to date.
        await Promise.all(opened.map(m => this.request("textDocument/documentSymbol", { textDocument: { uri: m.params.textDocument.uri } })));
        return this;
    }
    tell(messages) {
        for (const { method, params } of messages) {
            // An editor only reports what the server watches. The reference adds its watchers late, so it gets everything.
            if (method !== "workspace/didChangeWatchedFiles" || !this.isOurs || flags.has("--all-events")) { this.client.notify(method, params); continue; }
            const changes = params.changes.filter(c => this.watches(decodeURIComponent(c.uri.slice("file://".length))));
            if (changes.length) this.client.notify(method, { changes });
        }
    }
    /** As in Visual Studio Code: a pattern without a base only counts in the workspace. */
    watches(path) {
        return this.client.requests.filter(r => r.method === "client/registerCapability").flatMap(r => r.params.registrations)
            .filter(r => r.method === "workspace/didChangeWatchedFiles").flatMap(r => r.registerOptions.watchers)
            .some(({ globPattern: g }) => {
                const base = typeof g === "string" ? this.workspace.root : decodeURIComponent((g.baseUri.uri ?? g.baseUri).slice("file://".length));
                return path.startsWith(base + "/") && globPattern(g.pattern ?? g).test(typeof g === "string" ? path : path.slice(base.length + 1));
            });
    }
    /** `matters` is false for a question that only leads to a difference. Then nobody waits for what the server publishes. */
    async ask(step, matters = true) {
        const stopAfter = this.isFresh ? undefined : step.stopAfter ?? step.leaveAfter;
        const ws = this.workspace, uri = uriOf(ws.path(step.file)), at = ws.isOpen(step.file) ? ws.position(step.file, step.at) : undefined;
        if (!at) return undefined;
        const follow = followUps[step.kind], [, method, params] = table[follow?.[0] ?? step.kind];
        const asked = [method, { textDocument: { uri }, ...params(at, step.name, ws.text(step.file), uri) }];
        if (stopAfter !== undefined) {
            const id = this.client.next++, stopped = this.request(...asked, id);
            await new Promise(done => setTimeout(done, stopAfter));
            if (step.leaveAfter !== undefined) return undefined;
            this.client.notify("$/cancelRequest", { id });
            await stopped;
        }
        const first = await this.request(...asked);
        if (step.kind === "published") return matters ? this.published() : undefined;
        if (!follow) return first;
        const next = first.error ? [] : follow[1](first.result, uri);
        return next.length ? this.request(...next[step.pick % next.length].slice(1)) : { result: null };
    }
    async published() {
        // The reference sends them later than its answer.
        await new Promise(done => setTimeout(done, 400));
        const last = new Map(this.client.notifications.filter(n => n.method === "textDocument/publishDiagnostics").map(n => [n.params.uri, n.params]));
        return { result: [...last.values()].filter(p => p.diagnostics.length).sort((a, b) => a.uri < b.uri ? -1 : 1) };
    }
    request(method, params, id) {
        let timer;
        const late = new Promise(done => { timer = setTimeout(() => done({ error: { code: "timeout", message: `no answer after ${options.timeout} s` } }), +options.timeout * 1000); });
        return Promise.race([this.client.request(method, params, id), late]).finally(() => clearTimeout(timer));
    }
    stop() { this.client.process.kill("SIGKILL"); }
}

const SOLUTION = "solution";
function openProject(project) {
    if (project !== SOLUTION) return new Workspace(project.replace(/^~/, process.env.HOME));
    const directory = join(mkdtempSync(join(tmpdir(), "solution-")), SOLUTION);
    mkdirSync(directory);
    process.on("exit", () => rmSync(dirname(directory), { recursive: true, force: true }));
    execFileSync(process.execPath, [join(import.meta.dirname, "solution.mjs"), "--write", directory]);
    return new Workspace(directory);
}

const start = (command, workspace) => new Server(command, workspace).start();
/** A server that knows nothing of what came before, and so gets no question that is canceled. */
const startFresh = async (command, workspace) => Object.assign(await start(command, workspace), { isFresh: true });
const isLate = answer => answer?.error?.code === "timeout";
const hasCrashed = (server, from) => server.isOurs && server.client.stderr.includes("blood trap", from) && !server.client.stderr.includes("todo.blood", from);
const same = (step, a, b) => compareAnswers(step.kind, a, b) !== "different";
/** Nobody types faster than this. Some mistakes only show when a server has gone on with one edit before the next one comes. */
const breath = () => new Promise(done => setTimeout(done, 20));
/** The questions that go through several projects. Which ones depends on what earlier questions have loaded. */
const throughProjects = /^(references|groupedReferences|implementation|rename|fileRename|workspaceSymbol|incomingCalls|codeLensResolve)/;

/** What the answers to the last of the steps are, and what that means. `verdict` is undefined when there is no difference. */
async function judge(workspace, steps, refs = 1) {
    workspace.reset();
    const last = steps.at(-1), servers = how => Promise.all([options.tsb, ...Array(refs).fill(options.ref)].map(command => how(command, workspace)));
    const running = await servers(start), all = [...running];
    try {
        for (const step of steps.slice(0, -1)) {
            if (step.do === "ask") await Promise.all(running.map(s => s.ask(step, false)));
            else { const messages = workspace.apply(step); for (const s of running) s.tell(messages); await breath(); }
        }
        all.push(...await servers(startFresh));
        const written = all.map(s => s.client.stderr.length);
        const [ours, ...rest] = await Promise.all(all.map(s => s.ask(last))), theirs = rest.slice(0, refs), [newOurs, ...newTheirs] = rest.slice(refs);
        const answers = { tsb: ours, "new tsb": newOurs, reference: theirs[0], "new reference": newTheirs[0] };
        const agree = (a, list) => list.some(b => same(last, a, b)), areSure = list => list.every(a => same(last, a, list[0]));
        if (ours === undefined) return { answers };
        if (all.some((s, i) => hasCrashed(s, written[i]))) return { verdict: "crash", answers };
        // The reference can need minutes for a question about something that thousands of files use. That says nothing about tsb's answer.
        if (![ours, newOurs].some(isLate) && [...theirs, ...newTheirs].some(isLate)) return { verdict: "undecided", answers };
        const verdict = same(last, ours, newOurs)
            ? agree(ours, theirs) ? undefined : agree(ours, newTheirs) ? "reference" : areSure([...theirs, ...newTheirs]) ? "wrong" : "undecided"
            : !agree(newOurs, newTheirs) ? areSure(newTheirs) ? "wrong" : "undecided" : agree(ours, theirs) ? "stale-both" : "stale";
        if (verdict && all.some((s, i) => s.isOurs && s.client.stderr.includes("todo.blood", written[i]))) return { verdict: "left out", answers };
        if (throughProjects.test(last.kind) && (verdict === "wrong" || verdict === "stale")) {
            // The reference picks the projects to search by programs that it may not have updated since the last edit. This updates them.
            await Promise.all(all.map(s => s.ask({ ...last, kind: "workspaceSymbol", name: "zzNothing" })));
            const [now, ...others] = await Promise.all(running.map(s => s.ask(last)));
            if (agree(now, others)) return { verdict: "undecided", answers };
        }
        return { verdict, answers };
    } finally {
        for (const s of all) s.stop();
    }
}

/** The steps that are needed for the same verdict on the last one. */
async function shrink(workspace, steps, verdict) {
    const last = steps.at(-1);
    let tries = 0;
    const fails = async some => { tries++; return (await judge(workspace, [...some, last])).verdict === verdict; };
    let rest = steps.slice(0, -1);
    const edits = rest.filter(s => s.do !== "ask"), withStopped = rest.filter(s => s.do !== "ask" || s.stopAfter !== undefined || s.leaveAfter !== undefined);
    if (await fails(edits)) rest = edits;
    else if (withStopped.length > edits.length && await fails(withStopped)) rest = withStopped;
    for (let size = Math.ceil(rest.length / 2), changed = false; rest.length;) {
        for (let end = rest.length; end > 0; end -= size) {
            const some = [...rest.slice(0, Math.max(0, end - size)), ...rest.slice(end)];
            if (await fails(some)) { rest = some; changed = true; }
        }
        if (size > 1) size = Math.ceil(size / 2);
        else if (!changed) break;
        else changed = false;
    }
    return { steps: [...rest, last], tries };
}

const quoted = text => JSON.stringify(text.length > 120 && !flags.has("--full") ? `${text.slice(0, 80)}…${text.slice(-30)}` : text);
function describe(s) {
    const at = s.at && `${s.at.line + 1}:${s.at.character + 1}`;
    switch (s.do) {
        case "ask": return `${s.stopAfter !== undefined ? `cancel after ${s.stopAfter} ms, then ` : s.leaveAfter !== undefined ? `for ${s.leaveAfter} ms only ` : ""}ask ${s.kind} ${s.file} ${at}${s.name === undefined ? "" : " " + quoted(s.name)}  in ${quoted(s.at.text)}`;
        case "type": return `type ${s.file} ${at} in ${quoted(s.at.text)}${s.remove ? ` remove ${s.remove}` : ""}${s.insert ? ` insert ${quoted(s.insert)}` : ""}${s.disk ? " on disk" : ""}`;
        case "set": return `set ${s.file} ${s.key.join(".")} = ${JSON.stringify(s.value)}`;
        case "rename": return `rename ${s.file} to ${s.to}`;
        default: return `${s.do} ${s.file}${s.language ? ` as ${s.language}` : ""}${s.text === undefined ? "" : " " + quoted(s.text)}`;
    }
}
function show(title, steps, answers, root) {
    console.log(`\n${title}`);
    for (const s of steps) console.log(`  ${describe(s)}`);
    const texts = Object.entries(answers).filter(([, a]) => a).map(([who, a]) => [who, canonical(supported(steps.at(-1).kind, a)).replaceAll(uriOf(root), "").replaceAll(root, "")]);
    // Of lists, what isn't in all of them.
    const lists = texts.map(([who, text]) => { const r = JSON.parse(text).result, list = Array.isArray(r) ? r : r?.items ?? r?.documentChanges; return [who, Array.isArray(list) ? list.map(canonical) : undefined]; });
    if (!flags.has("--full") && lists.every(([, l]) => l)) {
        const shared = new Set(lists[0][1].filter(x => lists.every(([, l]) => l.includes(x))));
        if (lists.some(([, l]) => l.some(x => !shared.has(x)))) {
            for (const [who, l] of lists) console.log(`  ${(who + ":").padEnd(15)}${l.length} in the list, not shared: ${l.filter(x => !shared.has(x)).join(" ").slice(0, 2 * options.width)}`);
            return;
        }
    }
    let at = 0;
    while (at < texts[0]?.[1].length && texts.some(([, t]) => t !== texts[0][1]) && texts.every(([, t]) => t[at] === texts[0][1][at])) at++;
    at = Math.max(0, at - 80);
    for (const [who, text] of texts) console.log(`  ${(who + ":").padEnd(15)}${flags.has("--full") ? text : (at ? "…" : "") + text.slice(at, at + +options.width)}`);
}

/** How long a question that is canceled runs, in milliseconds. A checker answers most within the shortest, or while it is still being made. */
const DELAYS = [0, 1, 2, 5, 10, 20, 50, 100, 300];

/** Runs one seed, and returns the first difference of each kind with the steps up to it. */
async function explore(workspace, seed, times) {
    workspace.reset();
    const chooser = new Steps(workspace, table, followUps, { seed, profile: options.profile, edits: options.edits, ask: options.ask, skip: options.skip });
    const running = [await start(options.tsb, workspace), await start(options.ref, workspace)], steps = [], found = new Map();
    const act = step => {
        const messages = workspace.apply(step);
        if (messages.length === 0) return false;
        for (const s of running) s.tell(messages);
        steps.push(step);
        return true;
    };
    /** By kind, how many answers of the reference had something in them, were empty, and were errors. */
    const asked = {};
    try {
        for (const file of chooser.files.slice(0, 3)) act({ do: "open", file });
        for (let edits = 0, tries = 0; edits < +options.steps && tries < 20 * +options.steps; tries++) {
            if (edits > 0 && chooser.r.chance(+options.cancel)) {
                const left = chooser.question();
                if (left && left.kind !== "published") {
                    left.leaveAfter = chooser.r.pick(DELAYS);
                    await Promise.all(running.map(s => s.ask(left, false)));
                    steps.push(left);
                }
            }
            const step = edits === 0 ? undefined : chooser.edit();
            if (edits > 0 && (!step || !act(step))) continue;
            edits++;
            await breath();
            // Several edits can come before the next question.
            if (edits > 1 && chooser.r.chance(20)) continue;
            const fresh = await startFresh(options.tsb, workspace);
            for (let i = 0; i < 7; i++) {
                const question = chooser.question();
                if (!question) continue;
                if (question.kind !== "published" && chooser.r.chance(+options.cancel)) question.stopAfter = chooser.r.pick(DELAYS);
                const ours = [running[0], fresh], written = ours.map(s => s.client.stderr.length);
                const begun = performance.now(), [got, want, renewed] = await Promise.all([running[0], running[1], fresh].map(async (s, k) => {
                    const answer = await s.ask(question);
                    if (i === 0 && question.kind !== "published") times.push([k, step?.do ?? "start", performance.now() - begun]);
                    return answer;
                }));
                const count = asked[question.kind] ??= [0, 0, 0], result = want?.result?.items ?? want?.result;
                count[want?.error ? 2 : !result || result.length === 0 ? 1 : 0]++;
                steps.push(question);
                const verdict = ours.some((s, k) => hasCrashed(s, written[k])) ? "crash" : !same(question, got, renewed) ? same(question, got, want) ? "stale-both" : "stale" : same(question, got, want) ? undefined : "wrong";
                if (verdict === "stale-both" && (throughProjects.test(question.kind) || question.kind === "published")) continue;
                const key = `${verdict} ${question.kind}`;
                if (verdict && !found.has(key)) found.set(key, { verdict, steps: [...steps] });
            }
            fresh.stop();
        }
    } finally {
        for (const s of running) s.stop();
    }
    const stderr = running[0].client.stderr;
    return { found, asked, edits: steps.filter(s => s.do !== "ask").length, stderr };
}

if (flags.has("--replay")) {
    for (const name of names) {
        const finding = JSON.parse(readFileSync(name, "utf8")), workspace = openProject(finding.project);
        if (finding.allEvents) flags.add("--all-events"); else flags.delete("--all-events");
        const { verdict, answers } = await judge(workspace, finding.steps, +options.refs);
        show(`${name}: ${verdict ?? "no difference"}${finding.about ? `\n  ${finding.about}` : ""}`, finding.steps, answers, workspace.root);
        if (verdict) process.exitCode = 1;
        if (!flags.has("--keep")) workspace.remove();
    }
} else {
    const project = names[0], workspace = openProject(project), times = [], counts = {}, kinds = {};
    mkdirSync(options.out, { recursive: true });
    for (let seed = +options.seed; seed < +options.seed + +options.runs; seed++) {
        const begun = performance.now(), { found, asked, edits, stderr } = await explore(workspace, seed, times);
        console.log(`seed ${seed}: ${edits} edits, ${Object.values(asked).flat().reduce((a, b) => a + b, 0)} questions, ${found.size} kinds of differences, ${((performance.now() - begun) / 1000).toFixed(0)} s`);
        for (const [kind, all] of Object.entries(asked)) (kinds[kind] ??= [0, 0, 0]).forEach((n, i, total) => { total[i] = n + all[i]; });
        if (stderr) console.log(`  tsb wrote: ${stderr.slice(0, 400)}`);
        for (const { steps } of [...found.values()].slice(0, +options.most)) {
            const kind = steps.at(-1).kind, first = await judge(workspace, steps, +options.refs);
            const count = verdict => { counts[`${verdict} ${kind}`] = (counts[`${verdict} ${kind}`] ?? 0) + 1; };
            if (!["wrong", "stale", "stale-both", "crash"].includes(first.verdict)) {
                count(first.verdict ?? "gone");
                console.log(`  ${first.verdict ?? "gone"} when repeated: ${describe(steps.at(-1))}`);
                continue;
            }
            const small = await shrink(workspace, steps, first.verdict), { verdict, answers } = await judge(workspace, small.steps, +options.refs);
            count(verdict ?? "gone");
            const file = join(options.out, `${basename(project)}-${seed}-${verdict ?? "gone"}-${kind}.json`);
            writeFileSync(file, JSON.stringify({ project: project === SOLUTION ? project : resolve(project).replace(process.env.HOME, "~"), seed, verdict, allEvents: flags.has("--all-events"), steps: small.steps }, undefined, 1) + "\n");
            show(`${verdict} ${kind}, ${small.steps.length} of ${steps.length} steps after ${small.tries} tries: ${file}`, small.steps, answers, workspace.root);
            if (verdict && verdict !== "undecided") process.exitCode = 1;
        }
    }
    workspace.remove();
    console.log(`\nanswers with something in them, empty, errors: ${Object.entries(kinds).map(([kind, all]) => `${kind} ${all.join("/")}`).join(", ")}`);
    for (const [key, n] of Object.entries(counts).sort()) console.log(`${key}: ${n}`);
    const median = (who, what) => { const all = times.filter(t => t[0] === who && t[1] === what).map(t => t[2]).sort((a, b) => a - b); return `${all[all.length >> 1]?.toFixed(0)} (${all.at(-1)?.toFixed(0)})`; };
    for (const what of new Set(times.map(t => t[1]))) console.log(`first answer after ${what}: median (worst) tsb ${median(0, what)}, reference ${median(1, what)}, new tsb ${median(2, what)} ms`);
}
