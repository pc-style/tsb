// Runs conformance cases through the real TypeScript 7.1.2 binary, for `tsb-test --engine oracle`.
// usage: node oracle.mjs REQUESTS.jsonl RESPONSES.jsonl     (one JSON object per line, answered in order)
//
// The binary's own API compiles each case on an in-memory file system, so the harness's file layout, options and
// baseline rendering are tested against real diagnostics. Follows internal/testutil/harnessutil/harnessutil.go.
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

const reference = process.env.TSB_REFERENCE ?? path.join(os.homedir(), "ref/ts/tsc/internal");
const typescript = process.env.TSB_ORACLE ?? path.join(os.homedir(), "ref/tsc/node_modules/typescript");
const { API } = await import(`${typescript}/dist/api/sync/api.js`);
const { createFileSystemWithLib } = await import(`${typescript}/dist/api/fs.js`);

// Option names, kinds and enum spellings, read from the reference so that none are copied here.
const declarations = fs.readFileSync(`${reference}/tsoptions/declarations_generated.go`, "utf8");
const optionKinds = new Map();
for (const m of declarations.matchAll(/\n\t\{\n\t\tName: +"(\w+)",\n\t\tKind: +CommandLineOptionType(\w+)/g)) {
  optionKinds.set(m[1].toLowerCase(), { name: m[1], kind: m[2] });
}
for (const name of ["allowNonTsExtensions", "suppressOutputPathCheck"]) optionKinds.set(name.toLowerCase(), { name, kind: "Boolean" });

async function enumOf(file, name) {
  const module = await import(`${typescript}/enums/${file}.js`);
  return module[name];
}
const enumTypes = {
  ModuleKind: await enumOf("moduleKind", "ModuleKind"),
  ModuleResolutionKind: await enumOf("moduleResolutionKind", "ModuleResolutionKind"),
  ScriptTarget: await enumOf("scriptTarget", "ScriptTarget"),
  ModuleDetectionKind: await enumOf("moduleDetectionKind", "ModuleDetectionKind"),
  JsxEmit: await enumOf("jsxEmit", "JsxEmit"),
  NewLineKind: await enumOf("newLineKind", "NewLineKind"),
};
function enumMap(variable) {
  const from = declarations.indexOf(`var ${variable} = `);
  const body = declarations.slice(from, declarations.indexOf("\n})", from));
  const map = new Map();
  for (const m of body.matchAll(/\{Key: "([^"]+)", Value: (?:"([^"]+)"|core\.(\w+))\}/g)) {
    if (m[2] !== undefined) { map.set(m[1], m[2]); continue; }
    const type = Object.keys(enumTypes).sort((a, b) => b.length - a.length).find(t => m[3].startsWith(t));
    const value = enumTypes[type][m[3].slice(type.length)];
    // The API leaves out values it refuses, such as ES5; the cases that use them are skipped by the reference too.
    if (value !== undefined) map.set(m[1], value);
  }
  return map;
}
const enumMaps = new Map(Object.entries({
  lib: enumMap("LibMap"),
  moduleresolution: enumMap("moduleResolutionOptionMap"),
  module: enumMap("moduleOptionMap"),
  target: enumMap("targetOptionMap"),
  moduledetection: enumMap("moduleDetectionOptionMap"),
  jsx: enumMap("jsxOptionMap"),
  newline: enumMap("newLineOptionMap"),
}));

/** `getOptionValue`; paths arrive already resolved. */
function convert(name, text) {
  const option = optionKinds.get(name);
  if (!option) throw new Error(`Unknown compiler option '${name}'.`);
  switch (option.kind) {
    case "String": return [option.name, text];
    case "Number": return [option.name, Number.parseInt(text, 10)];
    case "Boolean": {
      const value = { true: true, false: false }[text.toLowerCase()];
      if (value === undefined) throw new Error(`Value for option '${name}' must be a boolean, got: ${text}`);
      return [option.name, value];
    }
    case "Enum": {
      const value = enumMaps.get(name).get(text.toLowerCase());
      if (value === undefined) throw new Error(`Unknown value '${text}' for option '${name}'`);
      return [option.name, value];
    }
    case "List": case "ListOrElement": {
      const trimmed = text.trim();
      if (trimmed === "" || trimmed.startsWith("-")) return [option.name, []];
      const parts = trimmed.split(",");
      if (name !== "lib") return [option.name, parts.filter(p => p !== "")];
      return [option.name, parts.map(p => {
        const file = enumMaps.get("lib").get(p.trim().toLowerCase());
        if (file === undefined) throw new Error(`Unknown value '${text}' for compiler option 'lib'`);
        return file;
      })];
    }
  }
  throw new Error(`Object type options like '${name}' are not supported`);
}

/** An in-memory file system with symlinks, served to the binary while it parses a `tsconfig.json`. */
class MemoryFs {
  constructor(files, links) {
    this.files = new Map(files);
    this.links = new Map(Object.entries(links));
    this.folders = new Set(["/"]);
    for (const p of [...this.files.keys(), ...this.links.keys()]) {
      for (let d = path.posix.dirname(p); !this.folders.has(d); d = path.posix.dirname(d)) this.folders.add(d);
    }
  }
  real(p) {
    for (let hops = 0; hops < 40; hops++) {
      let changed = false;
      for (let d = p; d !== "/" && d !== "."; d = path.posix.dirname(d)) {
        const target = this.links.get(d);
        if (target !== undefined) { p = path.posix.join(target, p.slice(d.length)); changed = true; break; }
      }
      if (!changed) return p;
    }
    return p;
  }
  entries(p) {
    const folder = this.real(p);
    const files = [], directories = [], symlinks = [];
    for (const f of this.files.keys()) if (path.posix.dirname(f) === folder) files.push(path.posix.basename(f));
    for (const d of this.folders) if (d !== "/" && path.posix.dirname(d) === folder) directories.push(path.posix.basename(d));
    for (const l of this.links.keys()) {
      if (path.posix.dirname(l) !== folder) continue;
      const target = this.real(l);
      if (this.files.has(target)) files.push(path.posix.basename(l));
      else if (this.folders.has(target)) directories.push(path.posix.basename(l));
      symlinks.push(path.posix.basename(l));
    }
    return { files, directories, symlinks };
  }
}

let configFs = new MemoryFs([], {});
const configCallbacks = {
  directoryExists: p => configFs.folders.has(configFs.real(p)),
  fileExists: p => configFs.files.has(configFs.real(p)),
  getAccessibleEntries: p => configFs.entries(p),
  readFile: p => configFs.files.get(configFs.real(p)),
  realpath: p => configFs.real(p),
  stat: p => {
    const text = configFs.files.get(configFs.real(p));
    if (text !== undefined) return { mode: 0o100644, size: text.length, mtime: new Date(0) };
    return configFs.folders.has(configFs.real(p)) ? { mode: 0o040755, size: 0, mtime: new Date(0) } : undefined;
  },
  writeFile: () => {},
  removeFile: () => {},
};

const apis = new Map();
function apiFor(kind, cwd, caseSensitive) {
  const key = `${kind}|${cwd}|${caseSensitive}`;
  let api = apis.get(key);
  if (!api) {
    // Each API is a compiler process, so keep only a few.
    if (apis.size >= 3) { const [k, old] = apis.entries().next().value; old.close(); apis.delete(k); }
    api = new API({ cwd, useCaseSensitiveFileNames: caseSensitive, ...(kind === "config" ? { fs: configCallbacks } : {}) });
    apis.set(key, api);
  }
  return api;
}

const TEST_LIB = path.join(reference, "../testdata/tests/lib");
let testLib;
function testLibFiles() {
  return testLib ??= fs.readdirSync(TEST_LIB, { recursive: true, withFileTypes: true }).filter(e => e.isFile()).map(e => {
    const full = path.join(e.parentPath, e.name);
    return ["/.lib/" + path.relative(TEST_LIB, full), fs.readFileSync(full, "utf8")];
  });
}

/** The platform package serves its libs from disk; the reference's harness has them inside the binary. */
const LIB_FOLDER = /^.*\/@typescript\/typescript-[^/]+\/lib\//;

/** `SkipUnsupportedCompilerOptions`, on the options that a `tsconfig.json` and the test add up to. */
function unsupported(options) {
  const { ModuleKind, ModuleResolutionKind } = enumTypes;
  if ([ModuleKind.AMD, ModuleKind.UMD, ModuleKind.System].includes(options.module)) return `unsupported module ${options.module}`;
  if ([ModuleResolutionKind.Node10, ModuleResolutionKind.Classic].includes(options.moduleResolution)) return "unsupported moduleResolution";
  for (const name of ["esModuleInterop", "allowSyntheticDefaultImports", "alwaysStrict"]) if (options[name] === false) return `unsupported ${name}=false`;
  if (options.baseUrl) return "unsupported baseUrl";
  if (options.outFile) return "unsupported outFile";
  if (options.target === 1) return "unsupported target ES5";
  return "";
}

/** One diagnostic as `OracleDiagnostic` in src/testrunner/oracle.blood, which sorts, merges and renders them. */
function plain(d) {
  return {
    file: (d.fileName ?? "").replace(LIB_FOLDER, "bundled:///libs/"),
    start: d.pos,
    end: d.end,
    code: d.code,
    category: d.category,
    text: d.text,
    chain: (d.messageChain ?? []).map(plain),
    related: (d.relatedInformation ?? []).map(plain),
  };
}

/** The reference checks files in the order that `@checkOrder` names. */
function checkerDiagnostics(program, order, createProgram) {
  const checked = program.getSourceFileNames().filter(f => !LIB_FOLDER.test(f));
  if (order === "reverse") {
    return [...checked.reverse().flatMap(f => program.getSemanticDiagnostics(f)), ...program.getGlobalDiagnostics()];
  }
  if (order === "isolated") {
    return checked.flatMap(f => createProgram(p => [...p.getSemanticDiagnostics(f), ...p.getGlobalDiagnostics()]));
  }
  // One file at a time, so that errors which land in whichever file is checked first are the same in every run. The whole
  // program adds the library's own; it must not repeat the others, since merging repeats sorts their related information.
  const asked = new Set(checked);
  return [
    ...checked.flatMap(f => program.getSemanticDiagnostics(f)),
    ...program.getSemanticDiagnostics().filter(d => !asked.has(d.fileName)), ...program.getGlobalDiagnostics(),
  ];
}

/**
 * What the parser says about every TypeScript and JavaScript file of the case. The options are always the same, so the
 * answer depends on the text and the name only: `noResolve` with every file a root parses each file and nothing else,
 * `checkJs` leaves out errors that the program adds for JavaScript, and `legacy` makes only `import` and `export` make a module.
 */
function syntaxErrors(request) {
  const files = new Map(request.units.filter(u => /\.[cm]?[jt]sx?$/.test(u.name)).map(u => [u.name, u.text]));
  if (files.size === 0) return [];
  const compilerOptions = {
    allowJs: true, checkJs: true, noLib: true, noResolve: true, types: [],
    target: enumTypes.ScriptTarget.ESNext, module: enumTypes.ModuleKind.ESNext, moduleDetection: enumTypes.ModuleDetectionKind.Legacy,
  };
  const snapshot = apiFor("compile", request.cwd, request.case_sensitive).createSnapshot({
    fileSystem: createFileSystemWithLib(files, {}),
    createPrograms: [{ rootFiles: [...files.keys()], compilerOptions }],
  });
  try { return snapshot.operation.createdPrograms[0].getSyntacticDiagnostics().map(plain); } finally { snapshot.dispose(); }
}

/** The syntax errors of a config file, which `parseConfigFile` leaves out: those of the same text as a JSON module. */
function configSyntaxErrors(request, config) {
  const compilerOptions = { noLib: true, noResolve: true, types: [], resolveJsonModule: true, module: enumTypes.ModuleKind.ESNext };
  const snapshot = apiFor("compile", request.cwd, request.case_sensitive).createSnapshot({
    fileSystem: createFileSystemWithLib(new Map([[config.name, config.text]]), {}),
    createPrograms: [{ rootFiles: [config.name], compilerOptions }],
  });
  try { return [...snapshot.operation.createdPrograms[0].getSyntacticDiagnostics()]; } finally { snapshot.dispose(); }
}

function run(request) {
  const response = { id: request.id };
  if (request.syntax) response.syntactic = syntaxErrors(request);
  if (request.load || request.errors || request.emit) compile(request, response);
  return response;
}

function compile(request, response) {
  const texts = new Map(request.units.map(u => [u.name, u.text]));
  const links = Object.fromEntries(request.symlinks.map(s => [s.link, s.target]));
  const settings = {};
  for (const s of request.options) { const [name, value] = convert(s.name, s.value); settings[name] = value; }

  let options = {}, configErrors = [], references, configNames, unitsLeft = request.units;
  if (request.config >= 0) {
    const config = request.units[request.config];
    unitsLeft = request.units.filter(u => u !== config);
    configFs = new MemoryFs(texts, links);
    const parsed = apiFor("config", request.cwd, request.case_sensitive).parseConfigFile(config.name);
    options = parsed.options ?? parsed.compilerOptions ?? {};
    configErrors = [...configSyntaxErrors(request, config), ...parsed.errors ?? []];
    options.configFilePath = config.name;
    references = parsed.projectReferences;
    configNames = new Set(parsed.fileNames);
  }
  options = { newLine: enumTypes.NewLineKind.CRLF, skipDefaultLibCheck: true, ...options, noErrorTruncation: true, ...settings };
  if (request.config < 0) {
    configNames = new Set((request.only_last ? unitsLeft.slice(-1) : unitsLeft).map(u => u.name));
  }
  if (request.roots) {
    // Files that an earlier compilation wrote: only the options and positions of the config count.
    configNames = new Set(request.roots);
    configErrors = [];
    references = undefined;
  }
  response.skip = unsupported(options);
  if (response.skip !== "") return;
  const compiled = unitsLeft.filter(u => configNames.has(u.name));
  const roots = compiled.map(u => u.name).filter(n => !/\.(json|tsbuildinfo)$/.test(n));
  let withLib = compiled.some(u => u.text.includes("/.lib/"));
  for (const lib of request.lib_files) {
    if (lib === "lib.d.ts" && !options.noLib) continue;
    roots.push(path.posix.join("/.lib", lib));
    withLib = true;
  }
  const files = unitsLeft.map(u => [u.name, u.text]);
  if (withLib) for (const [name, text] of testLibFiles()) if (!texts.has(name)) { files.push([name, text]); texts.set(name, text); }
  const symlinks = Object.fromEntries(Object.entries(links).map(([link, target]) => [link, { target }]));

  const fileSystem = createFileSystemWithLib(new Map(files), { symlinks });
  function withProgram(use) {
    const snapshot = apiFor("compile", request.cwd, request.case_sensitive).createSnapshot({
      fileSystem,
      createPrograms: [{
        rootFiles: roots,
        compilerOptions: options,
        options: { projectReferences: references, configFileParsingDiagnostics: configErrors },
      }],
    });
    try { return use(snapshot.operation.createdPrograms[0]); } finally { snapshot.dispose(); }
  }
  response.compiled = request.units.map(u => configNames.has(u.name));
  response.pretty = options.pretty === true;
  if (request.units.some(u => u.text.includes('"contentMappers"'))) response.unsupported = "content mappers, which the binary's API doesn't take";
  else if (request.check_order === "typesfirst" || request.check_order === "editorfirst") {
    response.unsupported = `@checkOrder: ${request.check_order}, which queries the checker in ways the binary's API can't`;
  }
  if (request.load && !response.unsupported?.startsWith("content mappers")) withProgram(program => {
    response.loading = [
      ...program.getConfigFileParsingDiagnostics(), ...program.getProgramDiagnostics(), ...program.getSyntacticDiagnostics(),
      ...program.getBindDiagnostics(),
    ].map(plain);
  });
  if (!response.unsupported && (request.errors || request.emit)) withProgram(program => {
    if (request.errors) {
      const all = [
        ...program.getConfigFileParsingDiagnostics(), ...program.getProgramDiagnostics(), ...program.getSyntacticDiagnostics(),
        ...checkerDiagnostics(program, request.check_order, withProgram),
      ];
      if (options.declaration || options.composite) all.push(...program.getDeclarationDiagnostics());
      if (request.capture_suggestions) all.push(...program.getSuggestionDiagnostics());
      response.diagnostics = all.map(plain);
    }
    if (request.emit) {
      response.emitted = {
        outputs: [...program.emitToString().outputFiles].map(([name, file]) => ({ name, text: file.text, source: file.sourceFileName ?? "" })),
        sources: [...program.getSourceFileNames()].map(n => n.replace(LIB_FOLDER, "bundled:///libs/")),
        has_diagnostics: response.diagnostics?.length > 0,
        declaration: !!(options.declaration ?? options.composite),
        declaration_map: !!options.declarationMap && !!(options.declaration ?? options.composite),
        source_map: !!options.sourceMap,
        inline_source_map: !!options.inlineSourceMap,
        no_check: !!options.noCheck,
        no_emit: !!options.noEmit,
        no_emit_on_error: !!options.noEmitOnError,
        declaration_dir_apart: !!options.outDir && !!options.declarationDir && options.outDir !== options.declarationDir,
        declaration_dir_only: !options.outDir && !!options.declarationDir,
        allow_js: !!(options.allowJs ?? options.checkJs),
      };
    }
  });
}

const [requestsPath, responsesPath] = process.argv.slice(2);
const out = fs.openSync(responsesPath, "w");
for (const line of fs.readFileSync(requestsPath, "utf8").split("\n")) {
  if (line === "") continue;
  const request = JSON.parse(line);
  let response;
  try { response = run(request); } catch (e) {
    response = { id: request.id, error: String(e?.message ?? e) };
    // A dead or confused compiler process must not fail the cases after this one.
    for (const api of apis.values()) try { api.close(); } catch {}
    apis.clear();
  }
  fs.writeSync(out, JSON.stringify(response) + "\n");
}
fs.closeSync(out);
for (const api of apis.values()) api.close();
