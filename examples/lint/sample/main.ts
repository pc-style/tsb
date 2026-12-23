import { first, save, type Item } from "./store";

const items: Item[] = [{ id: 1, name: "lamp" }];

// Wrong: if saving fails, nobody hears of it.
save(items[0]);
items.length > 0 && save(items[0]).then(() => console.log("saved"));
(save(items[0]).finally(() => console.log("done")));

// Fine: awaited, caught, handled, kept, or marked.
await save(items[0]);
save(items[0]).catch(console.error);
save(items[0]).then(() => {}, console.error);
const pending = save(items[0]);
void pending;

const lamp = first(items);
if (lamp !== null && lamp.id !== null) console.log(lamp.name);
if (null === pending) console.log("never");
