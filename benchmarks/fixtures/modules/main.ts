import { all, ok } from "./result";
import { route } from "./router";
import { NotFound, Store, type Entity } from "./store";

interface Post extends Entity {
  title: string;
  status: "draft" | "published";
  tags?: readonly string[];
}

const posts = new Store<Post>().add({ id: "1", title: "Hello", status: "draft" });
const stop = posts.on("added", (post) => console.log(post.title.toUpperCase()));

export const showPost = route("/users/:user/posts/:post", async ({ user, post }) => {
  const found = posts.get(post);
  if (!found.ok) {
    const missing: NotFound<string> = found.error;
    return { user, message: missing.message };
  }
  const { title, tags = [] } = found.value;
  return { user, title, tags: tags.map((tag) => tag.trim()).filter(Boolean) };
});

const pair = all([ok(1), ok("two")]);
if (pair.ok) {
  const [one, two] = pair.value;
  one.toFixed(two.length);
}

const drafts: Post[] | undefined = posts.by("status").get("draft");
export const firstTitle = drafts?.[0]?.title ?? "none";
stop();
