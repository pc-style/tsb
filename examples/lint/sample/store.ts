export interface Item { id: number; name: string; note?: string }

export async function save(item: Item): Promise<void> {
  if (item.name === undefined) throw new Error("no name");
  if (item.note === undefined) return;
  await Promise.resolve();
}

export function first<T>(items: T[]): T | null {
  const item = items[0];
  return items[0] === undefined || item === undefined ? null : item;
}
