import assert from "node:assert/strict";
import { readFile, readdir } from "node:fs/promises";
import { join } from "node:path";

const root = new URL("../dist-portfolio/", import.meta.url);
const index = await readFile(new URL("index.html", root), "utf8");
const headers = await readFile(new URL("_headers", root), "utf8");
for (const policy of [index, headers]) assert.match(policy, /connect-src 'none'/);
const privateSignatures = /https?:\/\/(?:localhost|127\.0\.0\.1|host\.docker\.internal)(?::\d+)?|\/api\/v1|X-Finora-CSRF|postgres(?:ql)?(?:\+psycopg)?:\/\/|BEGIN [A-Z ]*PRIVATE KEY/;
const files = await readdir(root, { recursive: true, withFileTypes: true });
for (const file of files.filter(entry => entry.isFile())) {
  assert.match(file.name, /^(?:_headers|[\w.-]+\.(?:css|js|html|svg))$/);
  const content = await readFile(join(file.parentPath, file.name), "utf8");
  // React Router uses this unqualified origin as a URL parsing fallback.
  // Browser validation separately checks that no request leaves the demo origin.
  const checked = content.replace(/=(?:`http:\/\/localhost`);|new URL\(`http:\/\/localhost`\)/g, "");
  assert.ok(!privateSignatures.test(checked), "Private signature in " + file.name);
}
console.log("Portfolio artifact policy and private signature checks passed.");
