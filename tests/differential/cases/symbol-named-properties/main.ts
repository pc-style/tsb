// Names made from unique symbols sort after all other names.
declare const buffer: unique symbol;
declare const zip: unique symbol;
interface Stream {
    [buffer](): void;
    [zip](): void;
    subscribe(): void;
    catch(): void;
}
type Expected<T> = { [K in keyof T as T[K] extends string ? never : K]: `Expected: ${T[K] extends Function ? "function" : "never"}` };
type Names<T> = { [K in keyof T | "drop"]: K extends keyof T ? "function" : "never" };
declare const stream: Stream;
const a: Expected<Stream> = stream;
const b: Names<Stream> = {};
const c: Record<typeof zip | typeof buffer | "subscribe" | "catch", string> = {};
export {};
