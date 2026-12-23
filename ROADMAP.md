# Roadmap

The remaining work, in order. Each step is done when its check passes, and a later step doesn't start while an earlier one
lacks hands. PROGRESS.md says who owns each part.

## 1. Check one file from end to end

- [ ] Bind every parsed file (thread 10). Check: symbols and flow nodes match the reference on the test files.
- [ ] Build a `Program` from a command line or a tsconfig (15, 15b, 17). Check: `--listFiles` and `--traceResolution` match.
- [ ] `Checker.new` (20). Check: it runs over the default libraries and reports no error.
- [ ] `tsb a.ts` reports `Type 'string' is not assignable to type 'number'` with the reference's exact text.

## 2. Pass the error baselines

- [ ] No checker function is left as a stub (20 to 29). Check: `tools/port/stubs.sh` reports 0.
- [ ] The conformance runner scores the Errors column for every case (18).
- [ ] Group the failures by the function that causes them, and give each group to its owner. Repeat until the deadline.
- [ ] Score the Types and Symbols columns, which find wrong types that cause no error.

## 3. Emit

- [ ] JavaScript: type erasure, then the transforms for older targets and CommonJS, then source maps (16).
- [ ] The emit resolver: which imports are used, constant enum values (unassigned).
- [ ] Declaration files (unassigned; needs the node builder from 29).

## 4. Speed

- [ ] Compare instantiation counts with tsc on the benchmark projects; they should be equal.
- [ ] Measure one thread, then several checkers, on every project that checks without a wrong error (19).
- [ ] Profile and fix the worst cost first (01). Known candidates: reserving the parser's node columns, which are 174 of the
      270 MiB it allocates.

## 5. Tooling

- [ ] `--incremental`, `--build` and project references.
- [ ] A language server: diagnostics, hover, go to definition.
- [ ] `--watch`.

## Not planned

- `--generateTrace`.
- The options TypeScript 7 removed, whose tests the reference's own runner skips too.
