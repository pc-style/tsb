type Params<Path extends string> = Path extends `${infer Head}/${infer Tail}`
  ? Params<Head> & Params<Tail>
  : Path extends `:${infer Name}`
    ? { [K in Name]: string }
    : {};

type Flat<T> = { [K in keyof T]: T[K] } & {};
export type RouteParams<Path extends string> = Flat<Params<Path>>;

export interface Route<Path extends string, Body> {
  path: Path;
  handle(params: RouteParams<Path>): Promise<Body>;
}

export function route<const Path extends string, Body>(
  path: Path,
  handle: (params: RouteParams<Path>) => Promise<Body>,
): Route<Path, Body> {
  return { path, handle };
}
