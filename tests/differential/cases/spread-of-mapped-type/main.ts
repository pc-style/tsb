// Asking whether a mapped type is empty instantiates its name type, and spreading a union asks several times.
interface Row {
    id: number;
    name: string;
}
type Without<T, N> = { [K in keyof T as K extends N ? never : K]: T[K] };
declare const row: Without<Row, "id"> | undefined;
export const copy: { name: number } = { name: 1, ...row };
