// Generates the site's TypeScript types from the shared snapshot JSON Schema.
//   node scripts/generate-types.mjs          write src/generated/snapshot.ts
//   node scripts/generate-types.mjs --check  fail if the committed file has drifted
import { readFile, writeFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { compile } from "json-schema-to-typescript";

const schemaPath = fileURLToPath(new URL("../../schema/snapshot.schema.json", import.meta.url));
const outPath = fileURLToPath(new URL("../src/generated/snapshot.ts", import.meta.url));

const schema = JSON.parse(await readFile(schemaPath, "utf8"));
const generated = await compile(schema, "SiteSnapshot", {
  additionalProperties: false,
  bannerComment:
    "/* Generated from schema/snapshot.schema.json by scripts/generate-types.mjs. Do not edit. */",
  unreachableDefinitions: true,
});

if (process.argv.includes("--check")) {
  const committed = await readFile(outPath, "utf8").catch(() => "");
  if (committed !== generated) {
    console.error(
      "src/generated/snapshot.ts has drifted from schema/snapshot.schema.json.\n" +
        "Run `npm run generate:types` and commit the result.",
    );
    process.exit(1);
  }
  console.log("Generated snapshot types match the schema.");
} else {
  await writeFile(outPath, generated);
  console.log(`Wrote ${outPath}`);
}
