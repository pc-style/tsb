import { createContext, forwardRef, memo, useCallback, useContext, useMemo, useReducer, useRef } from "react";
import type { ComponentPropsWithoutRef, PropsWithChildren, ReactNode } from "react";

interface Todo {
  id: number;
  text: string;
  done: boolean;
}

type Action = { type: "add"; text: string } | { type: "toggle"; id: number };

function reducer(todos: Todo[], action: Action): Todo[] {
  switch (action.type) {
    case "add":
      return [...todos, { id: todos.length, text: action.text, done: false }];
    case "toggle":
      return todos.map((todo) => (todo.id === action.id ? { ...todo, done: !todo.done } : todo));
  }
}

const Dispatch = createContext<((action: Action) => void) | null>(null);

const Input = forwardRef<HTMLInputElement, ComponentPropsWithoutRef<"input"> & { label: string }>(
  ({ label, ...props }, ref) => (
    <label>
      {label}
      <input ref={ref} {...props} />
    </label>
  ),
);

const Item = memo(function Item({ todo }: { todo: Todo }) {
  const dispatch = useContext(Dispatch);
  return (
    <li style={{ opacity: todo.done ? 0.5 : 1 }} onClick={() => dispatch?.({ type: "toggle", id: todo.id })}>
      {todo.text}
    </li>
  );
});

function List<T>({ items, render }: { items: readonly T[]; render: (item: T) => ReactNode }) {
  return <ul>{items.map(render)}</ul>;
}

export function App({ children }: PropsWithChildren) {
  const [todos, dispatch] = useReducer(reducer, []);
  const input = useRef<HTMLInputElement>(null);
  const open = useMemo(() => todos.filter((todo) => !todo.done), [todos]);
  const add = useCallback(() => dispatch({ type: "add", text: input.current?.value ?? "" }), []);
  return (
    <Dispatch.Provider value={dispatch}>
      <Input ref={input} label="New" onKeyDown={(event) => event.key === "Enter" && add()} />
      <List items={open} render={(todo) => <Item key={todo.id} todo={todo} />} />
      {children}
    </Dispatch.Provider>
  );
}
