import { Catalog, type Book } from "./catalog.js";

enum Shelf { Fiction = "F", Science = "S" }

const catalog = new Catalog<Book & { shelf: Shelf }>().add(
  { isbn: "0-14-243724-7", title: "Moby-Dick", shelf: Shelf.Fiction },
  { isbn: "0-553-38016-8", title: "A Brief History of Time", shelf: Shelf.Science, loan: { to: "Ada", due: new Date(2027, 0, 5) } },
);

for (const { title, loan } of catalog.onLoan()) {
  console.log(`${title} is with ${loan.to} until ${loan.due.toDateString()}`);
}
console.log(catalog.find("shelf", Shelf.Fiction)?.title ?? "nothing");
