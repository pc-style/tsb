/**
 * @typedef {{
 *   [K in "a" | "b"]: number
 * }} Both
 */
/** @type {Both} */
export const both = { a: 1, b: "2" };
/**
 * @typedef {{
 *   readonly [K in "a" | "b"]?: number
 * }} Some
 */
/** @type {Some} */
export const some = { c: 1 };
