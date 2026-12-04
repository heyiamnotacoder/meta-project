// Generates the site's TypeScript types from the shared JSON Schemas.
//   node scripts/generate-types.mjs          write src/generated/*.ts
//   node scripts/generate-types.mjs --check  fail if a committed file has drifted
import { readFile, writeFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { compile } from "json-schema-to-typescript";

const contracts = [
  { schema: "snapshot.schema.json", name: "SiteSnapshot", out: "snapshot.ts" },
  { schema: "benchmark.schema.json", name: "BenchmarkResults", out: "benchmark.ts" },
];
const check = process.argv.includes("--check");
let drifted = false;

for (const contract of contracts) {
  const schemaPath = fileURLToPath(new URL(`../../schema/${contract.schema}`, import.meta.url));
  const outPath = fileURLToPath(new URL(`../src/generated/${contract.out}`, import.meta.url));
  const schema = JSON.parse(await readFile(schemaPath, "utf8"));
  const generated = await compile(schema, contract.name, {
    additionalProperties: false,
    bannerComment: `/* Generated from schema/${contract.schema} by scripts/generate-types.mjs. Do not edit. */`,
    unreachableDefinitions: true,
  });

  if (check) {
    const committed = await readFile(outPath, "utf8").catch(() => "");
    if (committed !== generated) {
      console.error(
        `src/generated/${contract.out} has drifted from schema/${contract.schema}.\n` +
          "Run `npm run generate:types` and commit the result.",
      );
      drifted = true;
    } else {
      console.log(`Generated ${contract.out} types match the schema.`);
    }
  } else {
    await writeFile(outPath, generated);
    console.log(`Wrote ${outPath}`);
  }
}

if (drifted) process.exit(1);
