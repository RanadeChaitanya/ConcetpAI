// mermaid_validate (spec 6.6 and 9.3): reads {"source"} on stdin, writes {"ok", "error"}.
// mermaid.parse runs in Node without a DOM shim; only rendering needs a browser.
import mermaid from "mermaid";

let input = "";
for await (const chunk of process.stdin) input += chunk;
const { source } = JSON.parse(input);

let result = { ok: true, error: null };
if (typeof source !== "string" || !source.trim()) {
  result = { ok: false, error: "the diagram source is empty" };
} else {
  try {
    await mermaid.parse(source);
  } catch (error) {
    result = { ok: false, error: String(error.message ?? error).split("\n")[0] };
  }
}
process.stdout.write(JSON.stringify(result));
