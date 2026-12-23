interface User {
  id: number;
  name: string;
  email?: string;
}

const missing: User = { id: 1 };
const wrongType: User = { id: "1", name: "Ada" };
const extra: User = { id: 1, name: "Ada", age: 36 };

function initial(user: User): string {
  return user.email[0];
}

initial({ id: 1, name: "Ada" }, true);
missing.phone;
undeclared + 1;

function untyped(value) {
  return value;
}

type Shape = { kind: "circle"; radius: number } | { kind: "square"; side: number };
function area(shape: Shape): number {
  if (shape.kind === "circle") return shape.radius ** 2 * Math.PI;
  return shape.radius;
}
