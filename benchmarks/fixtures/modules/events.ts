type Handler<T> = (event: T) => void;

export class Emitter<Events extends Record<string, unknown>> {
  #handlers: { [K in keyof Events]?: Set<Handler<Events[K]>> } = {};

  on<K extends keyof Events>(name: K, handler: Handler<Events[K]>): () => void {
    const set = (this.#handlers[name] ??= new Set());
    set.add(handler);
    return () => set.delete(handler);
  }

  emit<K extends keyof Events>(name: K, ...args: Events[K] extends void ? [] : [Events[K]]): void {
    this.#handlers[name]?.forEach((handler) => handler(args[0] as Events[K]));
  }
}
