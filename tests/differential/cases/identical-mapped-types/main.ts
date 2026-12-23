// Comparing two mapped types for identity first asks whether the target is generic, which instantiates its name type.
type Without<T, N> = { [K in keyof T as K extends N ? never : K]: T[K] };
type Omitted<T, N> = { [K in keyof T as K extends N ? never : K]: T[K] };
type Same<A, B> = (<T>() => T extends A ? 1 : 2) extends <T>() => T extends B ? 1 : 2 ? true : false;
interface Row {
    id: number;
    name: string;
}
const same: Same<Without<Row, "id">, Omitted<Row, "id">> = false;
const different: Same<Without<Row, "id">, Omitted<Row, "name">> = true;
export default [same, different];
