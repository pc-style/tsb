// A union of named unions remembers those names. Each time something is taken out of it, tsc makes a new type for the names left.
type Status = 200 | 201 | 404;
type Name = "ok" | "created" | "missing";
declare const either: Status | Name | undefined;
export const a = either!;
export const b = either!;
export const c = [either!, either!];
