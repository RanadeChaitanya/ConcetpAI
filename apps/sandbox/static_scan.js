// Static scan of a simulation widget (spec Section 14.1). Reads the HTML on stdin and writes
// {"failures": [{"message", "line"}]} on stdout. An empty list means the widget passed.
import { readFileSync } from "node:fs";
import * as acorn from "acorn";
import { parse } from "parse5";

const MAX_BYTES = 60000;
const CDN_HOSTS = new Set(["cdn.jsdelivr.net", "cdnjs.cloudflare.com"]);
const FORBIDDEN = new Set([
  "fetch",
  "XMLHttpRequest",
  "WebSocket",
  "EventSource",
  "sendBeacon",
  "localStorage",
  "sessionStorage",
  "indexedDB",
  "eval",
  "Function",
  "importScripts",
]);
// Attributes that load a resource, per element.
const URL_ATTRS = {
  script: ["src"],
  link: ["href"],
  img: ["src", "srcset"],
  iframe: ["src", "srcdoc"],
  object: ["data"],
  embed: ["src"],
};
const PARSE = { ecmaVersion: "latest", locations: true, allowReturnOutsideFunction: true };

const failures = [];
const fail = (message, line) => failures.push({ message, line: line ?? null });

function allowedUrl(value, imageOk) {
  const url = value.trim();
  if (imageOk && /^(data|blob):/i.test(url)) return true;
  try {
    const parsed = new URL(url);
    // Pinned exact versions only (Section 5.4).
    return (
      parsed.protocol === "https:" &&
      CDN_HOSTS.has(parsed.host) &&
      /\d+\.\d+\.\d+/.test(parsed.pathname)
    );
  } catch {
    return false; // relative or malformed: it has no allowlisted origin
  }
}

function propertyName(node) {
  if (node.type !== "MemberExpression") return null;
  if (!node.computed && node.property.type === "Identifier") return node.property.name;
  if (node.property.type === "Literal" && typeof node.property.value === "string") {
    return node.property.value;
  }
  return null;
}

function isLiteralString(node) {
  if (node.type === "Literal") return typeof node.value === "string";
  return node.type === "TemplateLiteral" && node.expressions.length === 0;
}

function walk(node, visit) {
  if (!node || typeof node.type !== "string") return;
  visit(node);
  for (const [key, value] of Object.entries(node)) {
    if (key === "loc") continue;
    if (Array.isArray(value)) value.forEach((child) => walk(child, visit));
    else if (value && typeof value === "object") walk(value, visit);
  }
}

// Reports forbidden code in one parsed program; `offset` turns its lines into document lines.
function scanProgram(program, offset) {
  walk(program, (node) => {
    const line = node.loc.start.line + offset;
    const name = node.type === "Identifier" ? node.name : propertyName(node);
    if (name && FORBIDDEN.has(name)) fail(`Forbidden identifier: ${name}`, line);
    if (node.type === "MemberExpression") {
      const objectName = node.object.type === "Identifier" ? node.object.name : propertyName(node.object);
      if (name === "cookie") fail("Forbidden identifier: document.cookie", line);
      // `x.constructor.constructor("code")` reaches Function without naming it.
      if (name === "constructor") fail("Forbidden identifier: constructor", line);
      if ((name === "write" || name === "writeln") && objectName === "document") {
        fail(`Forbidden identifier: document.${name}`, line);
      }
    }
    if (node.type === "ImportExpression" || node.type === "ImportDeclaration") {
      fail("Imports are not allowed", line);
    }
    if (node.type === "CallExpression") {
      const callee = node.callee.type === "Identifier" ? node.callee.name : propertyName(node.callee);
      if (callee === "postMessage" && node.arguments.some((arg) => arg.value === "*")) {
        fail('postMessage to target origin "*"', line);
      }
      const [first] = node.arguments;
      if (callee === "createElement" && first && /^script$/i.test(String(first.value))) {
        fail("Dynamic script injection", line);
      }
    }
    if (node.type === "AssignmentExpression") {
      const target = propertyName(node.left);
      if ((target === "innerHTML" || target === "outerHTML") && !isLiteralString(node.right)) {
        fail(`${target} assigned a value that is not a string literal`, line);
      }
    }
  });
}

function parseJs(code, offset, sourceType = "script") {
  try {
    return acorn.parse(code, { ...PARSE, sourceType });
  } catch (error) {
    fail(`JavaScript syntax error: ${error.message}`, (error.loc?.line ?? 1) + offset);
    return null;
  }
}

function elements(node, found = []) {
  if (node.tagName) found.push(node);
  for (const child of node.childNodes ?? []) elements(child, found);
  if (node.content) elements(node.content, found); // <template>
  return found;
}

function attrLine(element, name) {
  const location = element.sourceCodeLocation;
  return location?.attrs?.[name]?.startLine ?? location?.startLine;
}

function scan(html) {
  if (Buffer.byteLength(html, "utf8") > MAX_BYTES) {
    fail(`The widget is larger than ${MAX_BYTES} bytes`, null);
    return;
  }
  const all = elements(parse(html, { sourceCodeLocationInfo: true }));
  const functions = new Set();
  for (const element of all) {
    const line = element.sourceCodeLocation?.startLine;
    const attrs = Object.fromEntries(element.attrs.map((attr) => [attr.name, attr.value]));
    const tag = element.tagName;
    for (const name of URL_ATTRS[tag] ?? []) {
      if (name in attrs && !allowedUrl(attrs[name], tag === "img" && name === "src")) {
        fail(`<${tag} ${name}> points outside the CDN allowlist`, attrLine(element, name));
      }
    }
    if (tag === "meta" && (attrs["http-equiv"] ?? "").toLowerCase() === "refresh") {
      fail('<meta http-equiv="refresh"> is not allowed', line);
    }
    if (tag === "base") fail("<base> is not allowed", line);
    if (tag === "form" && (attrs.action ?? "").trim() !== "") {
      fail("<form action> is not allowed", attrLine(element, "action"));
    }
    if (tag === "script" && !("src" in attrs)) {
      const text = element.childNodes.map((child) => child.value ?? "").join("");
      const offset = (element.childNodes[0]?.sourceCodeLocation?.startLine ?? line) - 1;
      const program = parseJs(text, offset, attrs.type === "module" ? "module" : "script");
      if (program) {
        scanProgram(program, offset);
        for (const statement of program.body) {
          if (statement.type === "FunctionDeclaration") functions.add(statement.id.name);
          if (statement.type === "VariableDeclaration") {
            for (const declaration of statement.declarations) {
              const kind = declaration.init?.type;
              if (kind === "FunctionExpression" || kind === "ArrowFunctionExpression") {
                functions.add(declaration.id.name);
              }
            }
          }
        }
      }
    }
  }
  // Handlers last: they may call any function the scripts declare.
  for (const element of all) {
    for (const attr of element.attrs) {
      if (!/^on/i.test(attr.name)) continue;
      const offset = attrLine(element, attr.name) - 1;
      const program = parseJs(attr.value, offset);
      if (!program) continue;
      scanProgram(program, offset);
      for (const name of freeNames(program)) {
        if (!functions.has(name) && name !== "event") {
          fail(`on${attr.name.slice(2)} refers to ${name}, which the widget does not define`, offset + 1);
        }
      }
    }
  }
}

// Identifiers a handler reads, leaving out property names and object keys.
function freeNames(program) {
  const names = new Set();
  const skip = new Set();
  walk(program, (node) => {
    if (node.type === "MemberExpression" && !node.computed) skip.add(node.property);
    if (node.type === "Property" && !node.computed) skip.add(node.key);
    if (node.type === "Identifier" && !skip.has(node)) names.add(node.name);
  });
  return names;
}

scan(readFileSync(0, "utf8"));
process.stdout.write(JSON.stringify({ failures }));
