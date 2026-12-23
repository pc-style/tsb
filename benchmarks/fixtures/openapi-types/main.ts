import type { components, operations, paths } from "@octokit/openapi-types";

type Schemas = components["schemas"];
type Repository = Schemas["full-repository"];
type Json<T> = T extends { content: { "application/json": infer Body } } ? Body : never;

type GetPaths = { [P in keyof paths]: paths[P] extends { get: object } ? P : never }[keyof paths];
type GetResponse<P extends GetPaths> = paths[P] extends { get: { responses: { 200: infer R } } } ? Json<R> : never;

declare function get<P extends GetPaths>(path: P): Promise<GetResponse<P>>;

export async function summary(): Promise<Pick<Repository, "name" | "stargazers_count"> & { issues: number }> {
  const repository = await get("/repos/{owner}/{repo}");
  const issues = await get("/repos/{owner}/{repo}/issues");
  const { name, stargazers_count } = repository;
  return { name, stargazers_count, issues: issues.length };
}

export type ListInput = operations["issues/list-for-repo"]["parameters"]["query"];
