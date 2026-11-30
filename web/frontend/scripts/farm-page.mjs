// Writes standalone pages of the farm figure for review with the anatomy scripts.
//   node scripts/farm-page.mjs   → figure-check/farm.html and farm-light.html
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import * as k from "../src/figure/kit/iso-kit.mjs";
import { buildFarm } from "../src/figure/farm.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const OUT = join(HERE, "..", "figure-check");
mkdirSync(OUT, { recursive: true });
const css = readFileSync(join(HERE, "..", "src", "figure", "farm.css"), "utf8");
const t0 = Date.now();
const { svg } = buildFarm();
console.log("built in", Date.now() - t0, "ms,", Math.round(svg.length / 1024), "KB");

for (const theme of ["dark", "light"]) {
  const body = k.plateHtml({
    fig: "Fig 1",
    title: "How your leaf is checked",
    hint: "Each place is one step of the check",
    readout: "Waiting for a leaf",
    keys: [],
    caption: "",
    body: `<div class="iso-stage">${svg}</div>`,
  });
  let html = k.pageHtml({ title: "Farm", theme, body, script: "", width: 1080 }).replace("</style>", `${css}</style>`);
  html = html.replace(/<body([^>]*?)class="iso"/, '<body$1class="iso farm"');
  if (!html.includes('class="iso farm"')) html = html.replace("<body", '<body class="iso farm"');
  writeFileSync(join(OUT, theme === "light" ? "farm-light.html" : "farm.html"), html);
}
console.log("wrote farm.html and farm-light.html");
