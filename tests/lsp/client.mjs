// A small LSP client over stdio, enough to ask two servers the same questions.
import { spawn } from "node:child_process";

/** The URI of a path as Visual Studio Code writes it: all punctuation is escaped but `-`, `.`, `_` and `~`. */
export const uriOf = path => "file://" + path.split("/").map(encodeURIComponent).join("/")
    .replace(/[!'()*]/g, c => "%" + c.charCodeAt(0).toString(16).toUpperCase());

export class Client {
    constructor(command, args, cwd) {
        this.process = spawn(command, args, { cwd, stdio: ["pipe", "pipe", "pipe"] });
        this.waiting = new Map();
        /** Everything the server sent on its own, in order. */
        this.notifications = [];
        this.requests = [];
        /** The user's settings by section, for a server that asks. */
        this.settings = {};
        this.stderr = "";
        this.next = 1;
        this.buffer = Buffer.alloc(0);
        this.exited = new Promise(done => this.process.on("exit", (code, signal) => {
            this.exit = { code, signal };
            for (const { resolve } of this.waiting.values()) resolve({ error: { code: "exit", message: `exited: ${code ?? signal}` } });
            this.waiting.clear();
            done(this.exit);
        }));
        this.process.stdout.on("data", chunk => this.read(chunk));
        this.process.stderr.on("data", chunk => { this.stderr += chunk; });
        this.process.stdin.on("error", () => {});
    }

    read(chunk) {
        this.buffer = Buffer.concat([this.buffer, chunk]);
        for (;;) {
            const end = this.buffer.indexOf("\r\n\r\n");
            if (end < 0) return;
            const length = Number(/Content-Length: *(\d+)/i.exec(this.buffer.toString("latin1", 0, end))[1]);
            if (this.buffer.length < end + 4 + length) return;
            const message = JSON.parse(this.buffer.toString("utf8", end + 4, end + 4 + length));
            this.buffer = this.buffer.subarray(end + 4 + length);
            this.receive(message);
        }
    }

    receive(message) {
        if (message.method === undefined) {
            this.waiting.get(message.id)?.resolve(message);
            this.waiting.delete(message.id);
        } else if (message.id === undefined) {
            this.notifications.push(message);
        } else {
            this.requests.push(message);
            const result = message.method === "workspace/configuration" ? message.params.items.map(i => this.settings[i.section] ?? null) : null;
            this.send({ id: message.id, result });
        }
    }

    send(message) {
        const body = Buffer.from(JSON.stringify({ jsonrpc: "2.0", ...message }));
        this.process.stdin.write(`Content-Length: ${body.length}\r\n\r\n`);
        this.process.stdin.write(body);
    }

    /** Sends raw bytes, for messages that are wrong on purpose. */
    raw(text) { this.process.stdin.write(text); }

    notify(method, params) { this.send({ method, params }); }

    /** Answers `{ result }` or `{ error }`. */
    request(method, params, id = this.next++) {
        if (this.exit) return Promise.resolve({ error: { code: "exit", message: `exited: ${this.exit.code ?? this.exit.signal}` } });
        const answer = new Promise(resolve => this.waiting.set(id, { resolve }));
        this.send({ id, method, params });
        return answer.then(({ result, error }) => error ? { error } : { result });
    }

    async initialize(root, { capabilities = {}, initializationOptions, locale } = {}) {
        const uri = root && uriOf(root);
        const answer = await this.request("initialize", {
            processId: null, rootUri: uri ?? null, capabilities, initializationOptions, locale,
            workspaceFolders: uri ? [{ uri, name: "root" }] : null,
        });
        this.notify("initialized", {});
        return answer;
    }

    open(file, text, languageId = (/\.[cm]?jsx?$/.test(file) ? "javascript" : "typescript") + (file.endsWith("x") ? "react" : "")) {
        this.notify("textDocument/didOpen", { textDocument: { uri: uriOf(file), languageId, version: 1, text } });
    }

    async close() {
        if (this.exit) return this.exit;
        await this.request("shutdown", undefined);
        this.notify("exit", undefined);
        const timer = setTimeout(() => this.process.kill("SIGKILL"), 5000);
        await this.exited;
        clearTimeout(timer);
        return this.exit;
    }
}

/** What the comparisons say that their client can do. */
export const capabilities = {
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
        completion: { completionItem: { documentationFormat: ["markdown", "plaintext"] } },
        signatureHelp: { signatureInformation: { documentationFormat: ["markdown"], parameterInformation: { labelOffsetSupport: true }, activeParameterSupport: true } },
    },
};

/** JSON with sorted keys, so that only contents count. Each compiler has its lib files somewhere else. */
export const canonical = value => JSON.stringify(value, (_, v) => v && typeof v === "object" && !Array.isArray(v)
    ? Object.fromEntries(Object.entries(v).sort(([a], [b]) => a < b ? -1 : 1)) : v)
    ?.replaceAll(/(?:file|bundled):\/\/[^"]*\/(lib\.[\w.]*d\.ts)/g, "$1");
