# JavaScript

dryer reads `.js`, `.jsx`, `.mjs`, and `.cjs` files as JavaScript (`:language "javascript"`), and compares functions, generator functions, methods, class-field functions, and top-level arrow functions, function assignments, and default exports.

## Sub-features

- `javascript-extensions` `.js`, `.jsx`, `.mjs`, and `.cjs` files are discovered as `"javascript"` and pair across renamed locals, fields, and literals; `.test.*` and `.spec.*` files for each extension are skipped unless named explicitly.
- `javascript-mixed` in a mixed project containing JavaScript alongside other languages (such as TypeScript and Python), each language compares only with itself and reports its own `:language`.
- `javascript-control` a JavaScript project whose functions are structurally distinct reports `No duplicate candidates found.` and writes `{:candidates []}` to `.metrics/dry.edn`.
- `javascript-callee` a different called function, method, optional call (`foo?.(x)`), tagged template (`` tag`...` ``), `new` target, operator, template-interpolation call, or JSX expression call scores below `1.0`.
- `javascript-forms` functions, generator functions, class and object shorthand methods, class-field functions, CommonJS exports (`exports.x = ...`, `module.exports = ...`), and ESM default exports are compared; callbacks passed to a call (top-level or nested), function values in object literals (`key: function`), and functions inside another function are left out.

## How to get to it (user POV)

- Run `./dryer` or `./dryer src` in a JavaScript or mixed project, and inspect stdout and `.metrics/dry.edn`.
- To inspect every form dryer extracts from a file, run `./dryer --threshold 0 --min-lines 1 --min-nodes 1 <file>`.

## Driving it with verify-dryer

Preconditions:

- `$vd doctor` prints `doctor: ok`.
- `project=$($vd project empty)` for each recipe. `T` is the transcript path for the feature.

**javascript-extensions.** Put matching pairs in `.js`, `.jsx`, `.mjs`, and `.cjs`, plus skipped test files:

```bash
$vd put "$project" src/left.js <<'EOF'
function alpha(xs) {
  const ys = filter(xs, odd);
  const zs = map(ys, inc);
  return summarize(zs);
}
EOF
$vd put "$project" src/right.mjs <<'EOF'
export function beta(items) {
  const kept = filter(items, even);
  const out = map(kept, dec);
  return summarize(out);
}
EOF
$vd put "$project" src/card.jsx <<'EOF'
export function Card({ title, items }) {
  const kept = filter(items, isReady);
  const total = count(kept);
  return <section><h2>{title}</h2><p>{format(total)}</p></section>;
}
EOF
$vd put "$project" src/panel.jsx <<'EOF'
export function Panel({ heading, rows }) {
  const active = filter(rows, isOpen);
  const size = count(active);
  return <section><h2>{heading}</h2><p>{format(size)}</p></section>;
}
EOF
$vd put "$project" src/left.cjs <<'EOF'
exports.alpha = (xs) => {
  const ys = filter(xs, odd);
  const zs = map(ys, inc);
  return summarize(zs);
};
EOF
$vd put "$project" src/right.cjs <<'EOF'
module.exports = (items) => {
  const kept = filter(items, even);
  const out = map(kept, dec);
  return summarize(out);
};
EOF
$vd put "$project" src/left.test.js <<'EOF'
function alpha(xs) {
  const ys = filter(xs, odd);
  const zs = map(ys, inc);
  return summarize(zs);
}
EOF
$vd drive "$project" "$T"
$vd drive "$project" "$T" --edn
$vd drive "$project" "$T" src/left.js src/left.test.js
```

Pass: the first two drives exit `0`; stdout reports three `1.00` pairs (`src/card.jsx` with `src/panel.jsx`, `src/left.cjs` with `src/right.cjs`, `src/left.js` with `src/right.mjs`), all with `:language "javascript"`, and nothing names `src/left.test.js`. The third drive exits `0` and pairs `src/left.js` with `src/left.test.js` at `1.00`.

**javascript-mixed.** Put one JavaScript pair, one TypeScript pair with the same logic, and one Python pair, then run `$vd drive "$project" "$T" --edn`:

```bash
$vd put "$project" src/left.js <<'EOF'
export function alpha(xs) {
  const ys = filter(xs, odd);
  const zs = map(ys, inc);
  return summarize(zs);
}
EOF
$vd put "$project" src/right.mjs <<'EOF'
export function beta(items) {
  const kept = filter(items, even);
  const out = map(kept, dec);
  return summarize(out);
}
EOF
$vd put "$project" src/left.ts <<'EOF'
export function alpha(xs: number[]): number[] {
  const ys = filter(xs, odd);
  const zs = map(ys, inc);
  return summarize(zs);
}
EOF
$vd put "$project" src/right.ts <<'EOF'
export function beta(items: number[]): number[] {
  const kept = filter(items, even);
  const out = map(kept, dec);
  return summarize(out);
}
EOF
$vd put "$project" src/left.py <<'EOF'
def alpha(xs):
    ys = filter(xs, odd)
    zs = map(ys, inc)
    return summarize(zs)
EOF
$vd put "$project" src/right.py <<'EOF'
def beta(items):
    kept = filter(items, even)
    out = map(kept, dec)
    return summarize(out)
EOF
$vd drive "$project" "$T" --edn
```

Pass: exit `0`; three pairs at `:score 1.0`, one each for `"javascript"`, `"python"`, and `"typescript"`, and no cross-language pair between `.js`/`.mjs` and `.ts`.

**javascript-control.** Put structurally distinct JavaScript functions, then run `$vd drive "$project" "$T"`:

```bash
$vd put "$project" src/billing.js <<'EOF'
export function invoiceTotal(lines) {
  const active = filter(lines, isBillable);
  const prices = map(active, priceOf);
  return sum(prices);
}
EOF
$vd put "$project" src/cleanup.mjs <<'EOF'
export function purgeExpired(store, now) {
  if (!store.ready) {
    return 0;
  }
  for (const key of store.keys()) {
    if (store.expiresAt(key) < now) {
      store.delete(key);
    }
  }
  return store.size;
}
EOF
$vd drive "$project" "$T"
```

Pass: exit `0`; stdout is `No duplicate candidates found.` and `.metrics/dry.edn` is `{:candidates []}`.

**javascript-callee.** Score pairs that differ only in a callee, optional call, tagged template, `new` target, operator, or embedded call, with a renamed-local control first:

```bash
n=0
while IFS='|' read -r left right; do
  n=$((n + 1))
  printf 'function a(x, y) {\n  return %s;\n}\n' "$left" | $vd put "$project" "src/a$n.js"
  printf 'function b(x, y) {\n  return %s;\n}\n' "$right" | $vd put "$project" "src/b$n.js"
  $vd drive "$project" "$T" --edn --threshold 0 --min-lines 1 --min-nodes 1 "src/a$n.js" "src/b$n.js"
done <<'EOF'
x.filter(y)|y.filter(x)
x.filter(y)|x.select(y)
foo?.(x)|bar?.(x)
tag`a ${x}`|other`a ${x}`
new Map(x)|new Set(x)
`${approve(x)}`|`${reject(x)}`
<Card>{approve(x)}</Card>|<Card>{reject(x)}</Card>
x in y|x instanceof y
EOF
```

Pass: each drive exits `0` with one candidate; the first (`x.filter(y)` vs `y.filter(x)`) has `:score 1.0`, and every other pair has `:score` below `1.0`.

**javascript-forms.** Put this file, then run `$vd drive "$project" "$T" --threshold 0 --min-lines 1 --min-nodes 1 src/forms.js`:

```bash
$vd put "$project" src/forms.js <<'EOF'
export class Box {
  run(xs) {
    return xs;
  }
  handler = (xs) => {
    return xs;
  };
}
export function outer(xs) {
  function inner(ys) {
    return ys;
  }
  const cb = (zs) => zs;
  return inner(xs);
}
function* gen(xs) {
  yield* xs;
}
const api = {
  shorthand(xs) {
    return xs;
  },
  valueFn: function (xs) {
    return xs;
  },
};
exports.cjsArrow = (xs) => {
  return xs;
};
export default (xs) => {
  return xs;
};
xs.map((item) => item + 1);
EOF
$vd drive "$project" "$T" --threshold 0 --min-lines 1 --min-nodes 1 src/forms.js
```

Pass: exit `0`; the spans start on exactly these 7 lines: 2 (`run`), 5 (`handler`), 9 (`outer`), 16 (`gen`), 20 (`shorthand`), 27 (`exports.cjsArrow`), and 30 (`export default`). That is 21 `DUPLICATE` blocks. No span starts on line 10 (`inner`), 13 (`cb`), 23 (`valueFn`), or 33 (`xs.map` callback).
