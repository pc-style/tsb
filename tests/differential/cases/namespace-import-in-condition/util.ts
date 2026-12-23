import * as files from "./module";
// The reference to `other` asks what the condition `found` says about it. That resolves `files`, and makes the type of its module
// in a checker that infers the return type but doesn't check this file.
export const pick = (name: string, other: string) => {
    const found = files.find(name);
    if (found) return other;
};
