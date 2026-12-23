import { createHash } from "node:crypto";
import { once } from "node:events";
import { createReadStream } from "node:fs";
import { readdir, stat } from "node:fs/promises";
import { createServer, type IncomingMessage, type ServerResponse } from "node:http";
import { join } from "node:path";
import { Transform } from "node:stream";
import { pipeline } from "node:stream/promises";
import { parseArgs, promisify } from "node:util";

const { values } = parseArgs({ options: { root: { type: "string", default: "." }, port: { type: "string" } } });
const sleep = promisify(setTimeout);

async function* walk(dir: string): AsyncGenerator<{ path: string; size: number }> {
  for (const entry of await readdir(dir, { withFileTypes: true })) {
    const path = join(dir, entry.name);
    if (entry.isDirectory()) yield* walk(path);
    else yield { path, size: (await stat(path)).size };
  }
}

async function digest(path: string): Promise<string> {
  const hash = createHash("sha256");
  await pipeline(createReadStream(path), hash);
  return hash.digest("hex");
}

const upper = new Transform({
  transform(chunk: Buffer, _encoding, done) {
    done(null, chunk.toString("utf8").toUpperCase());
  },
});

const server = createServer(async (request: IncomingMessage, response: ServerResponse) => {
  for await (const { path, size } of walk(values.root)) {
    upper.write(`${path}\t${size}\t${await digest(path)}\n`);
  }
  response.end(request.url);
});

server.listen(Number(values.port ?? process.env["PORT"] ?? 0));
await once(server, "listening");
await sleep(10);
