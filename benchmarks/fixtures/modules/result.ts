export type Result<T, E = Error> = { ok: true; value: T } | { ok: false; error: E };

export const ok = <T>(value: T): Result<T, never> => ({ ok: true, value });
export const err = <E>(error: E): Result<never, E> => ({ ok: false, error });

export function all<const R extends readonly Result<unknown, unknown>[]>(
  results: R,
): Result<{ -readonly [K in keyof R]: Extract<R[K], { ok: true }>["value"] }, Extract<R[number], { ok: false }>["error"]> {
  const values: unknown[] = [];
  for (const result of results) {
    if (!result.ok) return result as never;
    values.push(result.value);
  }
  return ok(values) as never;
}
