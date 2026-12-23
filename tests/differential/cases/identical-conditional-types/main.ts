import { Input } from "./types";
export class Base<S> {
    create<Self>(data: Input<any, S, S>): void;
    create(data: Input<any, S, S>) {}
}
