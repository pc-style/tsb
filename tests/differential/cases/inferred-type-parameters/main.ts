// `compose(before, log)` takes over the type parameters of `log`, and is compared with `log` as if they were others.
interface Effect<A, E> {
    value: A;
    error: E;
}
declare function compose<A, B, C>(before: (a: A) => B, after: (b: B) => C): (a: A) => C;
declare const log: <E, R>(app: Effect<string, E>) => Effect<string, E | R>;
declare const before: any;
export const middleware = before ? compose(before, log) : log;
