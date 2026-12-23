import { err, ok, type Result } from "./result";
import { Emitter } from "./events";

export interface Entity {
  readonly id: string;
}

type Changes<T extends Entity> = { added: T; removed: T["id"]; cleared: void };

export class NotFound<Id extends string> extends Error {
  constructor(readonly id: Id) {
    super(`no entity ${id}`);
  }
}

export class Store<T extends Entity> extends Emitter<Changes<T>> implements Iterable<T> {
  private readonly items = new Map<T["id"], T>();

  add(item: T): this {
    this.items.set(item.id, item);
    this.emit("added", ...([item] as never));
    return this;
  }

  get<Id extends T["id"] & string>(id: Id): Result<T, NotFound<Id>> {
    const item = this.items.get(id);
    return item ? ok(item) : err(new NotFound(id));
  }

  by<K extends keyof T>(key: K): Map<T[K], T[]> {
    const groups = new Map<T[K], T[]>();
    for (const item of this) {
      const group = groups.get(item[key]);
      if (group) group.push(item);
      else groups.set(item[key], [item]);
    }
    return groups;
  }

  *[Symbol.iterator](): Iterator<T> {
    yield* this.items.values();
  }
}
