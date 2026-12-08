// Shared by the films (ad.html, golive.html): the print filters, the people, the type and the motion.
// A film defines TIMING, S (scene starts), C (cues) and ORDER (its scenes) before it calls these.

document.body.insertAdjacentHTML("afterbegin", `<svg width="0" height="0" style="position:absolute">
  <defs>
    <filter id="press" x="-5%" y="-15%" width="110%" height="130%">
      <feTurbulence type="fractalNoise" baseFrequency="0.04" numOctaves="2" seed="4" result="warp"/>
      <feDisplacementMap in="SourceGraphic" in2="warp" scale="5" xChannelSelector="R" yChannelSelector="G" result="rough"/>
      <feTurbulence type="fractalNoise" baseFrequency="0.6" numOctaves="3" seed="9" result="grit"/>
      <feColorMatrix in="grit" type="matrix" values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  -5 0 0 0 3.55" result="holes"/>
      <feComposite in="rough" in2="holes" operator="in"/>
    </filter>
    <filter id="paint" x="-4%" y="-4%" width="108%" height="108%">
      <feTurbulence type="fractalNoise" baseFrequency="0.03" numOctaves="2" seed="2" result="warp"/>
      <feDisplacementMap in="SourceGraphic" in2="warp" scale="3.5" xChannelSelector="R" yChannelSelector="G" result="edge"/>
      <feTurbulence type="fractalNoise" baseFrequency="0.012 0.55" numOctaves="2" seed="6" result="brush"/>
      <feColorMatrix in="brush" type="matrix" values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0.9 0 0 0 -0.32" result="streak"/>
      <feComposite in="streak" in2="edge" operator="in" result="strokes"/>
      <feTurbulence type="fractalNoise" baseFrequency="0.9" numOctaves="2" seed="11" result="dust"/>
      <feColorMatrix in="dust" type="matrix" values="0 0 0 0 1  0 0 0 0 1  0 0 0 0 1  -2 0 0 0 0.72" result="specks"/>
      <feComposite in="specks" in2="edge" operator="in" result="light"/>
      <feMerge><feMergeNode in="edge"/><feMergeNode in="strokes"/><feMergeNode in="light"/></feMerge>
    </filter>
    <symbol id="arrow" viewBox="0 0 38 50"><path d="M3 3 L3 40 L13 31 L20 47 L27 44 L20 28 L34 28 Z" fill="#1E3557" stroke="white" stroke-width="3" stroke-linejoin="round"/></symbol>
  </defs>
</svg>
<svg id="grain" width="1080" height="1080"><filter id="g"><feTurbulence type="fractalNoise" baseFrequency=".85" numOctaves="3" stitchTiles="stitch"/>
<feColorMatrix values="0 0 0 0 .12  0 0 0 0 .10  0 0 0 0 .08  0 0 0 .24 0"/></filter><rect width="100%" height="100%" filter="url(#g)"/></svg>`);

const sceneEnd = id => { const i = ORDER.indexOf(id); return i < ORDER.length - 1 ? S[ORDER[i + 1]] : TIMING.duration + 1; };


// ---------- people: angular, faceless paper cut-outs, faceted, with a dry-brush texture ----------
const SKIN = ["#F2CDB0", "#E2AE8A", "#C08660", "#8A5A3C", "#5A3A28"];
const HAIR = { black: "#1D1B1A", white: "#ECE6DA", auburn: "#9C4A2A", brown: "#5B3A25", gray: "#8C8782", blond: "#D9B26A", red: "#B5452C" };
const SUIT = { gray: "#7A7570", char: "#2E2C2B", cream: "#E6DDCC", brick: "#9E3527", teal: "#3D7A80", ink: "#1E3557",
               mustard: "#D9A63E", sage: "#86AE9F", coral: "#EC6447", slate: "#5E6A70" };

function tint(hex, k) {  // k > 0: towards the paper, k < 0: towards ink
  const n = parseInt(hex.slice(1), 16), c = [n >> 16, (n >> 8) & 255, n & 255];
  const to = k > 0 ? [246, 240, 230] : [22, 18, 16], a = Math.abs(k);
  return "#" + c.map((v, i) => Math.round(v + (to[i] - v) * a).toString(16).padStart(2, "0")).join("");
}
const poly = (pts, fill, extra = "") => `<polygon points="${pts.map(([x, y]) => `${(x).toFixed(1)},${y}`).join(" ")}" fill="${fill}" ${extra}/>`;
const at = (pts, dx = 120) => pts.map(([x, y]) => [x + dx, y]);
const flip = pts => pts.map(([x, y]) => [-x, y]);

function person({ skin = 0, hair = "black", style = "short", suit = "gray", shirt = "#F4EFE6", tie = null,
                  glasses = false, sweater = false, turn = 0, arms = false, pocket = false }) {
  const sk = SKIN[skin], hc = HAIR[hair], sc = SUIT[suit], k = turn, s = Math.sign(k) || 1;
  const shade = "rgba(40,20,10,.15)";
  // the head: an angular mask, its chin and features pushed the way it turns
  let H = [[0, 64], [30, 70], [42, 96], [41, 124], [34, 150], [14, 170], [-2, 174], [-20, 166], [-36, 148], [-42, 122], [-41, 96], [-30, 70]];
  H = H.map(([x, y]) => [x * (1 - .14 * Math.abs(k)) + k * (y > 110 ? 8 : 3), y]);
  if (Math.abs(k) >= .5) {  // a nose on the side it looks to
    const nose = [[s * 44 + k * 3, 104], [s * 53 + k * 3, 124], [s * 43 + k * 3, 130]];
    if (s > 0) H.splice(3, 0, ...nose); else H.splice(10, 0, ...nose.slice().reverse());
  }
  const right = H.filter(([x]) => x >= 0);
  const faceShade = [...right, [9 + k * 6, 172], [11 + k * 6, 120], [5 + k * 3, 64]];
  const ears = Math.abs(k) < .5
    ? [-1, 1].map(e => `<ellipse cx="${120 + e * 41 + k * 6}" cy="124" rx="5.5" ry="11" fill="${tint(sk, -.12)}"/>`).join("")
    : `<ellipse cx="${120 - s * 30}" cy="124" rx="6" ry="12" fill="${tint(sk, -.12)}"/>`;
  const neck = at([[-14 + k * 6, 150], [14 + k * 6, 150], [16 + k * 4, 208], [-16 + k * 4, 208]]);
  const neckShade = at([[-14 + k * 6, 150], [14 + k * 6, 150], [15 + k * 6, 178], [-13 + k * 6, 186]]);
  const nose = Math.abs(k) < .5 ? poly(at([[2 + k * 8, 110], [11 + k * 9, 136], [1 + k * 8, 140]]), "rgba(40,20,10,.17)") : "";

  // hair: a sculpted block with a lighter facet, shifted with the turn
  const hx = pts => at(pts.map(([x, y]) => [x + k * 6, y]));
  const light = tint(hc, hair === "white" ? -.08 : .26);
  const HAIRS = {
    short: [[[-44, 112], [-45, 84], [-34, 62], [-12, 50], [16, 50], [38, 60], [47, 86], [45, 110], [37, 90], [20, 78], [-4, 80], [-28, 86], [-37, 100]],
            [[-12, 52], [16, 52], [32, 61], [4, 64], [-20, 68]]],
    bob: [[[-50, 96], [-42, 62], [-14, 48], [18, 48], [44, 62], [53, 98], [54, 160], [34, 162], [38, 104], [22, 80], [-6, 84], [-30, 96], [-36, 162], [-56, 160]],
          [[-42, 64], [-14, 50], [-2, 54], [-30, 80], [-46, 108]]],
    long: [[[-50, 96], [-42, 62], [-14, 48], [18, 48], [44, 62], [53, 98], [50, 150], [38, 150], [38, 104], [22, 80], [-6, 84], [-30, 96], [-38, 150], [-52, 150]],
           [[-42, 64], [-14, 50], [-2, 54], [-30, 80], [-46, 108]]],
    slick: [[[-44, 106], [-43, 72], [-26, 54], [8, 48], [38, 56], [49, 82], [45, 104], [32, 74], [2, 64], [-26, 74], [-36, 90]],
            [[-26, 56], [8, 50], [30, 56], [0, 60], [-22, 66]]],
    bun: [[[-44, 110], [-44, 80], [-30, 60], [0, 52], [30, 60], [44, 80], [44, 108], [34, 86], [0, 76], [-34, 86]],
          [[-30, 62], [0, 54], [20, 58], [-6, 64]]],
    afro: [[[-40, 98], [-30, 70], [0, 62], [30, 70], [40, 98], [26, 82], [0, 76], [-26, 82]], [[-28, 72], [0, 64], [14, 66], [-12, 72]]],
    bald: [[[-43, 92], [-36, 90], [-37, 128], [-44, 124]], null],
  };
  const [cap, facet] = HAIRS[style] || HAIRS.short;
  let back = "";
  if (style === "long") back = poly(hx([[-50, 100], [-58, 256], [58, 256], [50, 100]]), tint(hc, -.12));
  if (style === "afro") back = `<circle cx="${120 + k * 6}" cy="100" r="64" fill="${hc}"/><circle cx="${96 + k * 6}" cy="72" r="26" fill="${light}" opacity=".5"/>`;
  if (style === "bun") back = `<circle cx="${120 - k * 26}" cy="46" r="21" fill="${hc}"/>`;
  let front = poly(hx(cap), hc) + (facet ? poly(hx(facet), light) : "");
  if (style === "bald") front += poly(hx(flip(cap)), hc);

  // the body: padded, faceted shoulders
  const B = [[-114, 360], [-108, 262], [-100, 226], [-66, 210], [-18, 200], [18, 200], [66, 210], [100, 226], [108, 262], [114, 360]];
  let body = poly(at(B), sc)
    + poly(at([[2, 204], [18, 200], [66, 210], [100, 226], [108, 262], [114, 360], [8, 360]]), "rgba(0,0,0,.13)")
    + poly(at([[-100, 226], [-66, 210], [-40, 206], [-84, 240]]), tint(sc, .1))
    + `<path d="M${120 - 86} 244 L${120 - 92} 360 M${120 + 86} 244 L${120 + 92} 360" stroke="rgba(0,0,0,.16)" stroke-width="3"/>`;
  if (sweater) {
    body += poly(at([[-24, 200], [24, 200], [17, 216], [-17, 216]]), tint(sc, -.22));
  } else {
    body += poly(at([[-18, 201], [18, 201], [0, 270]]), shirt)
      + poly(at([[-19, 199], [-2, 214], [-22, 224]]), tint(shirt, -.1)) + poly(at([[19, 199], [2, 214], [22, 224]]), tint(shirt, -.16));
    if (tie) body += poly(at([[-5, 213], [5, 213], [4, 223], [-4, 223]]), tint(tie, -.15))
      + poly(at([[-4, 223], [4, 223], [8, 282], [0, 294], [-8, 282]]), tie) + poly(at([[0, 223], [4, 223], [8, 282], [0, 294]]), "rgba(0,0,0,.14)");
    body += poly(at([[-18, 201], [-37, 212], [-30, 226], [-41, 234], [-3, 298]]), tint(sc, -.2))
      + poly(at([[18, 201], [37, 212], [30, 226], [41, 234], [3, 298]]), tint(sc, -.12));
    if (pocket) body += poly(at([[-76, 264], [-56, 264], [-58, 255], [-66, 259], [-73, 253]]), "#F4EFE6");
  }
  if (arms) {
    body += poly(at([[-98, 314], [-30, 302], [60, 296], [100, 306], [102, 338], [60, 332], [-30, 336], [-100, 348]]), tint(sc, .07))
      + `<path d="M${120 - 98} 314 L${120 - 30} 302 L${120 + 60} 296 L${120 + 100} 306" stroke="rgba(0,0,0,.22)" stroke-width="4" fill="none"/>`
      + poly(at([[52, 296], [64, 297], [62, 332], [50, 332]]), shirt)
      + poly(at([[62, 296], [86, 300], [94, 312], [88, 328], [64, 330]]), sk)
      + `<path d="M${120 + 74} 306 L${120 + 90} 309 M${120 + 72} 316 L${120 + 89} 319" stroke="${tint(sk, -.25)}" stroke-width="2"/>`;
  }
  const specs = glasses
    ? `<g fill="none" stroke="#1D1B1A" stroke-width="5" stroke-linejoin="round">${poly(at([[-30 + k * 9, 112], [-7 + k * 9, 112], [-8 + k * 9, 127], [-28 + k * 9, 127]]), "none")}${poly(at([[5 + k * 9, 112], [28 + k * 9, 112], [27 + k * 9, 127], [6 + k * 9, 127]]), "none")}<path d="M${113 + k * 9} 116 L${125 + k * 9} 116"/></g>`
    : "";
  return `<svg viewBox="0 0 240 360"><g filter="url(#paint)">${back}
    ${poly(neck, sk)}${poly(neckShade, shade)}
    ${body}${ears}
    ${poly(at(H), sk)}${poly(at(faceShade), "rgba(40,20,10,.12)")}${nose}
    ${front}${specs}</g></svg>`;
}

// a head in profile, facing right, in one colour of the palette (like screen-printed inks)
function profile({ face, hair, cloth }) {
  const head = [[66, 120], [64, 84], [80, 52], [112, 32], [150, 28], [178, 40], [194, 66], [198, 92], [204, 104], [208, 116], [222, 138],
                [208, 144], [210, 152], [204, 158], [208, 164], [202, 170], [204, 186], [196, 198], [176, 206], [160, 206], [154, 216],
                [152, 252], [108, 254], [106, 206], [90, 192], [74, 164]];
  return `<svg viewBox="0 0 260 320"><g filter="url(#paint)">
    ${poly([[14, 320], [34, 270], [62, 246], [110, 238], [158, 242], [208, 262], [240, 320]], cloth)}
    ${poly([[110, 238], [158, 242], [150, 262], [118, 262]], tint(cloth, -.2))}
    ${poly(head, face)}
    ${poly([[170, 58], [194, 88], [204, 104], [178, 110], [160, 82]], tint(face, .14))}
    ${poly([[106, 206], [154, 216], [152, 236], [108, 228]], "rgba(0,0,0,.18)")}
    ${poly([[112, 118], [124, 112], [131, 128], [122, 146], [112, 140]], tint(face, -.16))}
    <path d="M177 104 L190 106" stroke="${tint(face, -.4)}" stroke-width="3.5" stroke-linecap="round" opacity=".75"/>
    ${poly([[58, 130], [54, 92], [70, 52], [104, 26], [148, 18], [184, 30], [202, 58], [198, 76], [176, 62], [150, 60], [136, 74],
             [128, 96], [112, 104], [100, 128], [92, 160], [74, 170]], hair)}
    ${poly([[104, 30], [148, 22], [178, 34], [150, 40], [118, 46]], tint(hair, hair === "#ECE6DA" ? -.1 : .2))}</g></svg>`;
}

// ---------- building the scenes ----------
const $ = id => document.getElementById(id);
function add(parent, html) { $(parent).insertAdjacentHTML("beforeend", html); }
function fig(parent, id, svg, x, y, w, extra = "") {
  add(parent, `<div class="fig" id="${id}" style="left:${x}px;top:${y}px;width:${w}px;${extra}">${svg}</div>`);
}
function headline(parent, id, script, serif, top, sizes = [68, 118], colors = ["var(--teal)", "var(--ink)"], inline = false) {
  const br = inline ? `<span style="display:inline-block;width:22px"></span>` : "<br>";
  add(parent, `<div class="head" id="${id}" style="top:${top}px;line-height:${inline ? 1.1 : 0.95}">
    <span class="script" id="${id}a" style="font-size:${sizes[0]}px;color:${colors[0]}">${script}</span>${br}<span class="serif" id="${id}b" style="font-size:${sizes[1]}px;color:${colors[1]}">${serif}</span></div>`);
}

// ---------- motion ----------
const clamp = (x, a = 0, b = 1) => Math.max(a, Math.min(b, x));
const ease = x => (x = clamp(x), x < .5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2);
const back = x => { x = clamp(x); const c = 1.9; return 1 + (c + 1) * Math.pow(x - 1, 3) + c * Math.pow(x - 1, 2); };
const p = (t, a, b) => ease((t - a) / (b - a));
const BEAT = 60 / 116;

function show(el, t, a, dur = .45, dy = 30, extra = "") {
  const i = p(t, a, a + dur);
  el.style.opacity = i;
  el.style.transform = `translateY(${(1 - i) * dy}px) ${extra}`;
}
function pop(el, t, a, base = "", dur = .4) {
  const k = back((t - a) / dur);
  el.style.opacity = clamp((t - a) / (dur * .4));
  el.style.transform = `${base} scale(${t < a ? .5 : .5 + .5 * k})`;
}
function write(el, t, a, dur = .7) {  // a handwritten word, written left to right
  const k = clamp((t - a) / dur);
  el.style.clipPath = `inset(-30% ${(1 - k) * 100}% -40% -10%)`;
  el.style.opacity = t < a ? 0 : 1;
}
function stamp(el, t, a, base = "") {  // a slab serif word, stamped: big, then pressed down
  const k = clamp((t - a) / .16);
  el.style.opacity = t < a ? 0 : 1;
  el.style.transform = `${base} scale(${1.35 - .35 * ease(k)}) rotate(${-3 + 3 * k}deg)`;
}
function rise(el, t, a, dur = .55, dy = 120, base = "") {
  const k = back((t - a) / dur);
  el.style.transform = `${base} translateY(${(1 - k) * dy}px)`;
  el.style.opacity = clamp((t - a) / .15);
}
function scene(id, t) {
  const a = S[id], b = sceneEnd(id);
  const v = Math.min(id === "s1" ? 1 : clamp((t - a) / .35 + 1), clamp((b - t) / .35));
  $(id).style.opacity = v;
  $(id).style.visibility = v > 0 ? "visible" : "hidden";
}
function along(t, keys) {
  if (t <= keys[0][0]) return keys[0].slice(1);
  for (let i = 1; i < keys.length; i++) {
    if (t <= keys[i][0]) {
      const [t0, x0, y0] = keys[i - 1], [t1, x1, y1] = keys[i], k = ease((t - t0) / (t1 - t0));
      return [x0 + (x1 - x0) * k, y0 + (y1 - y0) * k];
    }
  }
  return keys[keys.length - 1].slice(1);
}
function cursor(prefix, t, keys, clicks) {
  const [x, y] = along(t, keys);
  Object.assign($(prefix + "cur").style, { left: x + "px", top: y + "px" });
  const clk = $(prefix + "clk"), last = clicks.filter(c => c[0] <= t).pop();
  if (last) {
    const k = clamp((t - last[0]) / .5);
    Object.assign(clk.style, { left: last[1] + 4 + "px", top: last[2] + 4 + "px", opacity: 1 - k, transform: `scale(${.4 + k})` });
  } else clk.style.opacity = 0;
}
