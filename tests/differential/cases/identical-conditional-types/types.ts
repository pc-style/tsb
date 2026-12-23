// The two parameters in main.ts are compared while `Extract<..>` is being simplified, which asks whether two conditional types are
// identical. Simplifying one of them again at that point instantiates more types than tsc does.
type Known<N> = N extends never ? any : N;
export type Input<C, V, N> = (Known<N> extends {} ? true : false) extends true ? V extends string ? any : any : Create<C, any>;
type Inbound<C> = { [R in Extract<C, any> as R & string]: R };
type Keys<C, M> = M extends keyof Inbound<C>
  ? Inbound<C> extends infer R ? R extends {} ? any extends never ? any : any : never : never
  : never;
type Optional<C, M> = Extract<Keys<C, M>, any>;
type Create<C, M extends string> = Pick<any, any> & Partial<Pick<any, Optional<C, M>>>;
