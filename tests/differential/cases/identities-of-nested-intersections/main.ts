// Whether a type is deeply nested depends on its identity and on those of the types around it. Asking for the identity of a mapped
// type can instantiate a type. So tsc asks for no more identities of an intersection once one of them is found.
type Named = Record<string, number>;
type Copy<T extends Named> = { [P in keyof T]: T[P] };
interface Client<T extends Named, U extends Named> {
    use<V extends Named>(value: V): Full<V, U>;
}
type Full<T extends Named, U extends Named> = Client<T, U> & Copy<T> & Copy<U>;
declare function create<T extends Named = {}, U extends Named = {}>(options?: { t?: T; u?: U }): Full<T, U>;
declare const options: { t?: Named; u?: Named };
declare let client: Full<{}, {}> | null;
client = create(options);
