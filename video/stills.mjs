// Render still frames from one bundle: node stills.mjs <composition> <props.json> <outdir> <sec> [sec ...]
// Used for layout checks and the review contact sheets.
import { bundle } from "@remotion/bundler";
import { renderStill, selectComposition } from "@remotion/renderer";
import fs from "node:fs";
import path from "node:path";

const [comp, propsPath, outDir, ...secs] = process.argv.slice(2);
const inputProps = JSON.parse(fs.readFileSync(propsPath, "utf8"));
const exe = process.env.REMOTION_BROWSER_EXECUTABLE ||
  "/opt/pw-browsers/chromium_headless_shell-1243/chrome-headless-shell-linux64/chrome-headless-shell";
const serveUrl = await bundle({ entryPoint: path.resolve("src/index.ts"), publicDir: path.resolve(process.env.PUBLIC_DIR || "public") });
const composition = await selectComposition({ serveUrl, id: comp, inputProps, browserExecutable: exe });
fs.mkdirSync(outDir, { recursive: true });
for (const s of secs) {
  const frame = Math.min(composition.durationInFrames - 1, Math.round(parseFloat(s) * composition.fps));
  const out = path.join(outDir, `${comp}_${String(s).padStart(7, "0")}.jpg`);
  await renderStill({ composition, serveUrl, output: out, frame, inputProps, imageFormat: "jpeg", jpegQuality: 80, browserExecutable: exe });
  console.log(out);
}
