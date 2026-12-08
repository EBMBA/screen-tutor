// Renders ad.html to an MP4: one headless Chrome, driven over the DevTools protocol, screenshots
// every frame after calling render(t); ffmpeg assembles them. Needs Node 22+, Google Chrome and ffmpeg.
//
// Run soundtrack.py first: it writes the timeline (timing-<lang>.json) and the sound (.cache/mix-<lang>.wav).
//   node assets/video/render.mjs            -> assets/share/screen-tutor-ad.mp4 (English)
//   node assets/video/render.mjs fr         -> assets/share/screen-tutor-ad-fr.mp4
//   node assets/video/render.mjs en --film=golive  -> assets/share/screen-tutor-golive.mp4
//   node assets/video/render.mjs en --at=3,14 --stills=DIR   -> a few frames as PNG, to check the layout
//
// The picture is kept in .cache/picture-<lang>.mp4: when neither the scene nor the timeline changed
// (a new music or a voice retake with soundtrack.py --keep-timing), only the sound is put back on it.
import { spawn, execFileSync } from "node:child_process";
import crypto from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const lang = process.argv[2] === "fr" ? "fr" : "en";
const option = name => (process.argv.find(a => a.startsWith(`--${name}=`)) || "").split("=")[1];
const film = option("film") || "ad";  // ad.html, or golive.html
const tag = film === "ad" ? lang : `${film}-${lang}`;
const out = path.join(here, "..", "share", `screen-tutor-${film}${lang === "fr" ? "-fr" : ""}.mp4`);
const FPS = 30, SIZE = 1080, PORT = 9333;
const CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
const cache = path.join(here, ".cache");
const timing = path.join(here, `timing-${tag}.json`);
const picture = path.join(cache, `picture-${tag}.mp4`);
const sound = path.join(cache, `mix-${tag}.wav`);

// everything the picture depends on
const inputs = [path.join(here, `${film}.html`), path.join(here, "film.js"), path.join(here, "film.css"), timing, path.join(here, "logo-plain.svg"),
                path.join(here, "..", lang === "fr" ? "app-window-fr.png" : "app-window.png")];
const hash = crypto.createHash("sha1");
for (const file of inputs) if (fs.existsSync(file)) hash.update(fs.readFileSync(file));
const key = hash.digest("hex");
const stamp = path.join(cache, `picture-${tag}.sha1`);

function mux() {
  const audio = fs.existsSync(sound) ? ["-i", sound, "-map", "0:v", "-map", "1:a", "-c:a", "aac", "-b:a", "192k", "-shortest"] : [];
  execFileSync("ffmpeg", ["-y", "-loglevel", "error", "-i", picture, ...audio, "-c:v", "copy", "-movflags", "+faststart", out]);
  console.log(`wrote ${out}`);
}

if (!option("at") && fs.existsSync(picture) && fs.existsSync(stamp) && fs.readFileSync(stamp, "utf8") === key) {
  console.log("picture unchanged: putting the new sound on it");
  mux();
  process.exit(0);
}

fs.mkdirSync(cache, { recursive: true });
const profile = fs.mkdtempSync(path.join(os.tmpdir(), "st-chrome-"));
const frames = fs.mkdtempSync(path.join(os.tmpdir(), "st-frames-"));
const chrome = spawn(CHROME, ["--headless=new", `--remote-debugging-port=${PORT}`, `--user-data-dir=${profile}`,
  "--hide-scrollbars", "--allow-file-access-from-files", "--force-color-profile=srgb", "about:blank"], { stdio: "ignore" });

async function pageSocket() {
  for (let i = 0; i < 50; i++) {
    try {
      const pages = await (await fetch(`http://127.0.0.1:${PORT}/json/list`)).json();
      const page = pages.find(p => p.type === "page");
      if (page) return page.webSocketDebuggerUrl;
    } catch {}
    await new Promise(r => setTimeout(r, 200));
  }
  throw new Error("Chrome did not start");
}

const ws = new WebSocket(await pageSocket());
await new Promise(r => ws.addEventListener("open", r, { once: true }));
let next = 0;
const waiting = new Map(), events = [];
ws.addEventListener("message", ({ data }) => {
  const msg = JSON.parse(data);
  if (msg.id && waiting.has(msg.id)) {
    const { resolve, reject } = waiting.get(msg.id);
    waiting.delete(msg.id);
    msg.error ? reject(new Error(msg.error.message)) : resolve(msg.result);
  } else if (msg.method) events.push(msg.method);
});
const send = (method, params = {}) => new Promise((resolve, reject) => {
  const id = ++next;
  waiting.set(id, { resolve, reject });
  ws.send(JSON.stringify({ id, method, params }));
});
const evaluate = async expression => (await send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true })).result.value;

try {
  await send("Page.enable");
  await send("Emulation.setDeviceMetricsOverride", { width: SIZE, height: SIZE, deviceScaleFactor: 1, mobile: false });
  const url = `file://${path.join(here, `${film}.html`)}?still#${lang}`;
  if (fs.existsSync(timing)) {
    await send("Page.addScriptToEvaluateOnNewDocument", { source: `window.TIMING = ${fs.readFileSync(timing, "utf8")};` });
  }
  await send("Page.navigate", { url });
  while (!events.includes("Page.loadEventFired")) await new Promise(r => setTimeout(r, 50));
  await evaluate("document.fonts.ready.then(() => Promise.all([...document.images].map(i => i.decode())))");
  if (option("at")) {  // stills only
    for (const t of option("at").split(",")) {
      await evaluate(`render(${Number(t)})`);
      const { data } = await send("Page.captureScreenshot", { format: "png" });
      fs.writeFileSync(path.join(option("stills"), `${lang}-${t}.png`), Buffer.from(data, "base64"));
    }
  } else {
    const duration = await evaluate("window.DURATION");
    const total = Math.round(duration * FPS);
    for (let i = 0; i < total; i++) {
      await evaluate(`render(${(i / FPS).toFixed(4)})`);
      const { data } = await send("Page.captureScreenshot", { format: "jpeg", quality: 94 });
      fs.writeFileSync(path.join(frames, `f${String(i).padStart(5, "0")}.jpg`), Buffer.from(data, "base64"));
      if (i % 150 === 0) process.stdout.write(`frame ${i}/${total}\n`);
    }
    execFileSync("ffmpeg", ["-y", "-loglevel", "error", "-framerate", String(FPS), "-i", path.join(frames, "f%05d.jpg"),
      "-c:v", "libx264", "-preset", "slow", "-crf", "20", "-pix_fmt", "yuv420p", picture]);
    fs.writeFileSync(stamp, key);
    mux();
  }
} finally {
  ws.close();
  const exited = new Promise(r => chrome.once("exit", r));
  chrome.kill();
  await exited;
  fs.rmSync(frames, { recursive: true, force: true });
  fs.rmSync(profile, { recursive: true, force: true });
}
