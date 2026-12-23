interface Order {
  id: number;
  status: "open" | "shipped" | "returned";
  lines: { sku: string; price: number }[];
}

const order: Order = { id: 1, status: "shiped", lines: [{ sku: "a", price: "3" }] };

function total(order?: Order) {
  return order.lines.reduce((sum, line) => sum + line.prize, 0);
}

function label(status: Order["status"]): string {
  switch (status) {
    case "open": return "In progress";
    case "shipped": return "On its way";
  }
}

total(order).toFixd(2);
