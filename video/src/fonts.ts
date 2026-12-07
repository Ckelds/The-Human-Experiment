// Space Grotesk (titles, numbers) and Inter (text, captions): both SIL OFL 1.1, files and licences in
// video/public/fonts. Rendering waits until they are loaded.
import { loadFont } from "@remotion/fonts";
import { continueRender, delayRender, staticFile } from "remotion";

const handle = delayRender("Loading fonts");
Promise.all([
  loadFont({ family: "Grotesk", url: staticFile("fonts/space-grotesk-latin-500-normal.woff2"), weight: "500" }),
  loadFont({ family: "Grotesk", url: staticFile("fonts/space-grotesk-latin-700-normal.woff2"), weight: "700" }),
  loadFont({ family: "Inter", url: staticFile("fonts/inter-latin-500-normal.woff2"), weight: "500" }),
  loadFont({ family: "Inter", url: staticFile("fonts/inter-latin-700-normal.woff2"), weight: "700" }),
])
  .then(() => continueRender(handle))
  .catch((err) => {
    console.error("Font loading failed", err);
    continueRender(handle);
  });
