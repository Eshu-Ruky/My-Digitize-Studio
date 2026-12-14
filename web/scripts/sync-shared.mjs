// Copies the font files and the shared JSON (fonts/catalog.json,
// shared/pricing.json) from the repository root into the web app, so the
// browser and the API read the same fonts and prices. Runs before dev/build.
import { cpSync, mkdirSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const web = join(dirname(fileURLToPath(import.meta.url)), "..");
const root = join(web, "..");

mkdirSync(join(web, "lib/generated"), { recursive: true });
cpSync(join(root, "fonts/catalog.json"), join(web, "lib/generated/fonts.json"));
cpSync(join(root, "shared/pricing.json"), join(web, "lib/generated/pricing.json"));
cpSync(join(root, "fonts/files"), join(web, "public/fonts"), { recursive: true });
console.log("synced fonts and pricing from the repository root");
