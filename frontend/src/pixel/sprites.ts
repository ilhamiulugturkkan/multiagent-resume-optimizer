// Every sprite in the workshop, drawn as text: one character per pixel (see palette.ts).

export type Grid = readonly string[];
export type Pixel = readonly [x: number, y: number, color: string];

/** Paints `layers` onto a blank w×h grid; later layers cover earlier ones. */
export function compose(w: number, h: number, layers: [Grid, number, number][]): Grid {
  const rows = Array.from({ length: h }, () => Array<string>(w).fill("."));
  for (const [grid, dx, dy] of layers) {
    grid.forEach((row, y) => {
      [...row].forEach((ch, x) => {
        const tx = x + dx, ty = y + dy;
        if (ch !== "." && tx >= 0 && tx < w && ty >= 0 && ty < h) rows[ty][tx] = ch;
      });
    });
  }
  return rows.map((r) => r.join(""));
}

function paint(grid: Grid, pixels: Pixel[]): Grid {
  const rows = grid.map((r) => [...r]);
  for (const [x, y, c] of pixels) rows[y][x] = c;
  return rows.map((r) => r.join(""));
}

// ---- the agents: one robot body, recolored (B = body, D = shade) ----

export const ROBOT: Grid = [
  ".......yy.......",
  ".......kk.......",
  "..kkkkkkkkkkkk..",
  "..kcccccccccck..",
  "..kcGGGGGGGGck..",
  "..kcGGGGGGGGck..",
  "..kcGGGGGGGGck..",
  "..kcGGGGGGGGck..",
  "..kcccccccccck..",
  "..kkkkkkkkkkkk..",
  "......kkkk......",
  "..kkkkkkkkkkkk..",
  ".kBkBBBBBBBBkBk.",
  ".kBkBBBBBBBBkBk.",
  ".kBkBBDDDDBBkBk.",
  ".kkkBBBBBBBBkkk.",
  "...kBBBBBBBBk...",
  "...kkkkkkkkkk...",
  "....kDk..kDk....",
  "...kkkk..kkkk...",
];

const twoByTwo = (x: number, y: number, c: string): Pixel[] =>
  [[x, y, c], [x + 1, y, c], [x, y + 1, c], [x + 1, y + 1, c]];

/** Faces drawn on the robot's screen (columns 4–11, rows 4–7). */
export const ROBOT_FACE = {
  open: [...twoByTwo(5, 5, "L"), ...twoByTwo(9, 5, "L"), [7, 7, "L"], [8, 7, "L"]] as Pixel[],
  blink: [[5, 6, "L"], [6, 6, "L"], [9, 6, "L"], [10, 6, "L"], [7, 7, "L"], [8, 7, "L"]] as Pixel[],
  // working: eyes turned right, toward the work on the desk; the mouth moves
  work: (mouthOpen: boolean): Pixel[] => [
    ...twoByTwo(6, 5, "L"), ...twoByTwo(10, 5, "L"),
    [8, 7, "L"], ...(mouthOpen ? ([[9, 7, "L"]] as Pixel[]) : []),
  ],
  happy: [
    [4, 6, "L"], [5, 5, "L"], [6, 6, "L"], [9, 6, "L"], [10, 5, "L"], [11, 6, "L"],
    [6, 7, "L"], [7, 7, "L"], [8, 7, "L"], [9, 7, "L"],
  ] as Pixel[],
  failed: [
    [4, 4, "r"], [6, 4, "r"], [5, 5, "r"], [4, 6, "r"], [6, 6, "r"],
    [9, 4, "r"], [11, 4, "r"], [10, 5, "r"], [9, 6, "r"], [11, 6, "r"],
    [6, 7, "r"], [7, 7, "r"], [8, 7, "r"], [9, 7, "r"],
  ] as Pixel[],
};

// ---- you: the one human in the loop ----

export const HUMAN: Grid = [
  "................",
  "....kkkkkkkk....",
  "...kWWWWWWWWk...",
  "..kWWWWWWWWWWk..",
  "..kWWccccccWWk..",
  "..kWccccccccWk..",
  "..kcccccccccck..",
  "...kcccccccck...",
  "....kkkkkkkk....",
  "......kcck......",
  "...kkkkkkkkkk...",
  "..kRRRRRRRRRRk..",
  ".kRkRRRRRRRRkRk.",
  ".kRkRRRRRRRRkRk.",
  ".kRkRRRRRRRRkRk.",
  ".kkkRRRRRRRRkkk.",
  "...kRRRRRRRRk...",
  "...kkkkkkkkkk...",
  "....kWk..kWk....",
  "...kkkk..kkkk...",
];

export const HUMAN_FACE = {
  open: [[6, 5, "k"], [9, 5, "k"], [7, 7, "R"], [8, 7, "R"]] as Pixel[],
  blink: [[5, 5, "k"], [6, 5, "k"], [9, 5, "k"], [10, 5, "k"], [7, 7, "R"], [8, 7, "R"]] as Pixel[],
  work: (mouthOpen: boolean): Pixel[] =>
    [[7, 5, "k"], [10, 5, "k"], [8, 7, "R"], ...(mouthOpen ? ([[9, 7, "R"]] as Pixel[]) : [])],
  happy: [[5, 5, "k"], [6, 4, "k"], [7, 5, "k"], [8, 5, "k"], [9, 4, "k"], [10, 5, "k"],
          [5, 6, "R"], [6, 7, "R"], [7, 7, "R"], [8, 7, "R"], [9, 7, "R"], [10, 6, "R"]] as Pixel[],
  failed: [[6, 5, "k"], [9, 5, "k"], [6, 7, "k"], [7, 7, "k"], [8, 7, "k"], [9, 7, "k"]] as Pixel[],
};

// ---- props: what each agent works on, 12×12, a few frames each ----

const PAGE: Grid = [
  "kkkkkkkk",
  "kppppppk",
  "kpkkkkpk",
  "kppppppk",
  "kpkkkppk",
  "kppppppk",
  "kpkkkkpk",
  "kppppppk",
  "kpkkpppk",
  "kppppppk",
  "kkkkkkkk",
];

const MAGNIFIER: Grid = [
  ".kkk..",
  "kpcck.",
  "kccck.",
  "kccck.",
  ".kkkw.",
  "....ww",
];

/** Parser: a magnifying glass moving over your resume. */
export const PARSER_PROP: Grid[] = [
  compose(12, 12, [[PAGE, 0, 0], [MAGNIFIER, 3, 1]]),
  compose(12, 12, [[PAGE, 0, 0], [MAGNIFIER, 5, 3]]),
  compose(12, 12, [[PAGE, 0, 0], [MAGNIFIER, 4, 6]]),
  compose(12, 12, [[PAGE, 0, 0], [MAGNIFIER, 2, 4]]),
];

function clipboard(checked: number): Grid {
  const box = (i: number) => (i < checked ? "g" : "d");
  return [
    "...kkkk.....",
    ".kkyyyykk...",
    ".kppppppk...",
    `.kp${box(0)}pkkpk...`,
    ".kppppppk...",
    `.kp${box(1)}pkkpk...`,
    ".kppppppk...",
    `.kp${box(2)}pkkpk...`,
    ".kppppppk...",
    `.kp${box(3)}pkkpk...`,
    ".kkkkkkkk...",
    "............",
  ];
}

/** Job analyst: ticks requirements off a checklist. */
export const JOB_PROP: Grid[] = [clipboard(1), clipboard(2), clipboard(3), clipboard(4)];

function scale(tilt: number): Grid {
  const rows = Array.from({ length: 12 }, () => Array<string>(12).fill("."));
  const put = (x: number, y: number, c: string) => { rows[y][x] = c; };
  put(5, 0, "y"); put(6, 0, "y");
  for (let x = 1; x <= 10; x++) put(x, 1, "k");
  for (let y = 2; y <= 8; y++) { put(5, y, "k"); put(6, y, "k"); }
  for (let x = 4; x <= 7; x++) put(x, 9, "k");
  [..."kwwwwk"].forEach((c, i) => put(3 + i, 10, c));
  for (let x = 3; x <= 8; x++) put(x, 11, "k");
  const pan = (left: boolean, drop: number) => {
    const sx = left ? 1 : 10, px = left ? 0 : 8, top = 4 + drop;
    for (let y = 2; y < top; y++) put(sx, y, "k");
    [..."kyyk"].forEach((c, i) => put(px + i, top, c));
    put(px + 1, top + 1, "k"); put(px + 2, top + 1, "k");
  };
  pan(true, tilt);
  pan(false, -tilt);
  return rows.map((r) => r.join(""));
}

/** Gap analyzer: weighs your resume against the job. */
export const GAP_PROP: Grid[] = [scale(0), scale(1), scale(0), scale(-1)];

function typewriter(typed: number, keyDown: number): Grid {
  const line = "kkkk".slice(0, typed).padEnd(4, "p");
  const keys = ["krpkpkpkpkrk", "krkpkpkpkprk"];
  const pressed = (row: string, i: number) =>
    i < 0 ? row : row.slice(0, i) + "y" + row.slice(i + 1);
  return [
    "...kkkkkk...",
    "...kppppk...",
    `...k${line}k...`,
    "...kppppk...",
    ".kkkkkkkkkk.",
    "kRRRRRRRRRRk",
    pressed(keys[0], keyDown),
    pressed(keys[1], keyDown < 0 ? -1 : keyDown + 1),
    "krrrrrrrrrrk",
    "kkkkkkkkkkkk",
    "............",
    "............",
  ];
}

/** Rewriter: types a better bullet. */
export const REWRITER_PROP: Grid[] = [
  typewriter(1, 3), typewriter(2, 7), typewriter(3, 5), typewriter(4, -1),
];

const STAMP: Grid = [
  "..kkkk..",
  "..kwwk..",
  "..kwwk..",
  ".kkkkkk.",
  ".krrrrk.",
  ".kkkkkk.",
];

const SHEET = (marked: boolean): Grid => [
  ".kkkkkkkkkk.",
  marked ? ".kpprrrrppk." : ".kppppppppk.",
  marked ? ".kprppppprk." : ".kppppppppk.",
  ".kkkkkkkkkk.",
];

/** Critic: stamps each rewrite after checking it. */
export const CRITIC_PROP: Grid[] = [
  compose(12, 12, [[SHEET(false), 0, 8], [STAMP, 2, 0]]),
  compose(12, 12, [[SHEET(false), 0, 8], [STAMP, 2, 3]]),
  compose(12, 12, [[SHEET(true), 0, 8], [STAMP, 2, 1]]),
  compose(12, 12, [[SHEET(true), 0, 8], [STAMP, 2, 0]]),
];

const YES: Grid = ["kkkkk", "kggpk", "kppgk", "kgpgk", "kkkkk"];
const NO: Grid = ["kkkkk", "kprpk", "krprk", "kprpk", "kkkkk"];
const POINTER: Grid = ["k...", "kk..", "kpk.", "kppk", "kkkk"];

/** You: keep the original or take the rewrite. */
export const YOU_PROP: Grid[] = [
  compose(12, 12, [[YES, 0, 2], [NO, 7, 2], [POINTER, 2, 7]]),
  compose(12, 12, [[YES, 0, 2], [NO, 7, 2], [POINTER, 5, 7]]),
  compose(12, 12, [[YES, 0, 2], [NO, 7, 2], [POINTER, 8, 7]]),
  compose(12, 12, [[YES, 0, 2], [NO, 7, 2], [POINTER, 5, 7]]),
];

function printer(out: number): Grid {
  const sheet = ["..kppppppk..", "..kpkkkkpk..", "..kppppppk..", "..kpkkpppk.."];
  return [
    "..kkkkkkkk..",
    "..kppppppk..",
    "kkkkkkkkkkkk",
    "ksssssssssyk",
    "kssssssssssk",
    "kSSSSSSSSSSk",
    "kkkkkkkkkkkk",
    ...sheet.slice(0, out),
    ...(out > 0 ? ["..kkkkkkkk.."] : []),
    ...Array(Math.max(0, 5 - out - (out > 0 ? 1 : 0))).fill("............"),
  ];
}

/** Assembler: prints the final resume. */
export const ASSEMBLER_PROP: Grid[] = [printer(0), printer(1), printer(2), printer(3), printer(4)];

// ---- small things ----

export const DOC: Grid = [
  "kkkkk.",
  "kpppkk",
  "kpkkpk",
  "kppppk",
  "kpkkpk",
  "kppppk",
  "kpkkpk",
  "kkkkkk",
];

export const CHECK_BADGE: Grid = [
  ".kkkkk.",
  "kgggggk",
  "kggggpk",
  "kpggpgk",
  "kgppggk",
  "kgggggk",
  ".kkkkk.",
];

export const CROSS_BADGE: Grid = [
  ".kkkkk.",
  "krrrrrk",
  "krprprk",
  "krrprrk",
  "krprprk",
  "krrrrrk",
  ".kkkkk.",
];

export function thinkingBubble(dots: number): Grid {
  const d = (i: number) => (i < dots ? "kk" : "pp");
  return [
    ".kkkkkkkkkkk.",
    "kpppppppppppk",
    `kpp${d(0)}p${d(1)}p${d(2)}pk`,
    `kpp${d(0)}p${d(1)}p${d(2)}pk`,
    "kpppppppppppk",
    ".kkkkkkkkkkk.",
    "...kpk.......",
    "....k........",
  ];
}

export const QUESTION_BUBBLE: Grid = [
  ".kkkkkkk.",
  "kpppppppk",
  "kppkkpppk",
  "kppppkppk",
  "kpppkpppk",
  "kpppppppk",
  "kpppkpppk",
  ".kkkkkkk.",
  "..kpk....",
  "...k.....",
];

export { paint };
