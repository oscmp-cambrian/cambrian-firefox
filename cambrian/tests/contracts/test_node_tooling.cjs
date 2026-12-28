// Run after npm ci in a Firefox tooling package that uses modern glob.
const assert = require("node:assert/strict");
const fs = require("node:fs/promises");
const { createRequire } = require("node:module");
const os = require("node:os");
const path = require("node:path");

async function check(root) {
  const lock = JSON.parse(
    await fs.readFile(path.join(root, "package-lock.json"), "utf8"),
  );
  const consumers = new Map();
  for (const [key, entry] of Object.entries(lock.packages)) {
    const range = entry.dependencies?.glob || entry.devDependencies?.glob || "";
    if (!/^[~^]?(9|1[0-4])\./.test(range)) continue;
    const fromConsumer = createRequire(path.join(root, key, "package.json"));
    consumers.set(fromConsumer.resolve("glob"), key);
  }
  assert.ok(
    consumers.size,
    "The selected package must consume a modern version of glob",
  );
  const dir = await fs.mkdtemp(path.join(os.tmpdir(), "firefox-node-tooling-"));
  try {
    await fs.mkdir(path.join(dir, "nested"));
    await fs.writeFile(path.join(dir, "nested", "included.js"), "");
    await fs.writeFile(path.join(dir, "nested", "ignored.js"), "");
    for (const [resolved, key] of consumers) {
      const { glob } = require(resolved);
      const found = await glob("**/*.js", {
        cwd: dir,
        ignore: "**/ignored.js",
      });
      assert.deepEqual(found, ["nested/included.js"], key);
    }
  } finally {
    await fs.rm(dir, { recursive: true, force: true });
  }
}

check(path.resolve(process.argv[2] || ".")).catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
