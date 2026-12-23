// A suggestion about a deprecated signature writes the signature's type, which creates types.
declare namespace React {
    /** @deprecated use `Element` */
    type Child = string | number;
    /** @deprecated use `create` */
    function make<P extends { a: string }>(type: (props: P) => void, props?: P & { key?: string }): P;
    function make(type: string): string;
}
export const x = React.make((props: { a: "x" }) => {}, { a: "x" });
export const y: React.Child = 1;
export const z = [x, y, { a: 1 as const, b: x }] as const;
