// The names of ./types are walked for ./first, where X is known already. In ./second, X is only a type.
import { X } from "./first";
import { X as Y } from "./second";
new X().c;
new Y();
