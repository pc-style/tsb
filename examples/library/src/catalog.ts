export interface Book {
  readonly isbn: string;
  title: string;
  loan?: { to: string; due: Date };
}

export type OnLoan = Book & { loan: NonNullable<Book["loan"]> };

export function isOnLoan(book: Book): book is OnLoan {
  return book.loan !== undefined;
}

export class Catalog<T extends Book> {
  readonly #books = new Map<string, T>();

  add(...books: T[]): this {
    for (const book of books) this.#books.set(book.isbn, book);
    return this;
  }

  find<K extends keyof T>(key: K, value: T[K]): T | undefined {
    return [...this.#books.values()].find((book) => book[key] === value);
  }

  onLoan(): (T & OnLoan)[] {
    return [...this.#books.values()].filter((book): book is T & OnLoan => isOnLoan(book));
  }
}
