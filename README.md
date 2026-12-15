# dryer

dryer finds candidate duplicate code in Clojure, Java, Go, TypeScript, JavaScript, Rust, Python, and C#. One run detects the language of each source file, normalizes that language's forms, and reports pairs whose structure is close enough to review.

Clojure follows [dry4clj](https://github.com/unclebob/dry4clj). The other languages use the same idea on the functions and methods [crapper](https://github.com/unclebob/crapper) and [mutator](https://github.com/unclebob/mutator) already treat as one unit. A form is only compared with forms written in the same language.

The score is Jaccard similarity of structural fingerprints:

```text
score = shared fingerprints / all fingerprints seen in either form
```

A score of `1.0` means the normalized structures have the same fingerprint set. The default `--threshold 0.82` reports candidates close enough to be worth review.

These two functions score `1.0`. The names, locals, predicates, and mapped functions differ, and those incidental symbols normalize away. A default run still skips them: they are three lines, and the default minimum is four.

```clojure
(defn alpha [xs]
  (let [ys (filter odd? xs)]
    (map inc ys)))

(defn beta [items]
  (let [kept (filter even? items)]
    (map dec kept)))
```

The same shape in the other languages scores `1.0` too: the called function or method stays, and the locals do not.

```java
int alpha(int[] xs) {
  int[] ys = filter(xs, odd);
  return map(ys, inc);
}
```

```python
def beta(items):
    kept = filter(items, even)
    return map(kept, dec)
```

What stays is the call or method name, the operator, and the shape of the tree. What drops out is the local name, the field name, the literal, and the keyword. A Clojure keyword call `(:kind m)` and `(:id row)` is the same shape. So is `order.total` and `row.amount`.

## Run

```bash
./dryer
```

The first run creates `.venv` and installs the tool. On Windows, run `dryer.cmd`. It creates `.venv` with Python 3.11+ (`py -3`, falling back to `python`), runs in UTF-8 mode, and sends setup output to stderr so stdout stays clean. If `.venv` is broken or out of date (for example after a Python upgrade, an interrupted install, or an incompatible parser package), the next run rebuilds `.venv` automatically while leaving unrelated directories and symlinks/junctions untouched. From a project root it walks the tree, skips `test`, `spec`, `vendor`, `node_modules`, `target`, and C# test projects, and writes two results:

- a report on stdout, closest match first
- `.metrics/dry.edn`, replaced on every successful analysis

```bash
./dryer src/demo src/ui          # these files and trees
./dryer --changed                # git additions and edits
./dryer billing                  # path fragment
./dryer --threshold 0.9 src
./dryer --edn --min-lines 3 src
```

```text
--threshold N    Minimum structural similarity score, from 0 to 1, default 0.82
--min-lines N    Minimum source lines in a candidate form, default 4
--min-nodes N    Minimum normalized syntax nodes, default 20
--format F       text or edn, default text
--edn            Same as --format edn
--text           Same as --format text
```

Normalized syntax nodes are the structural pieces left after incidental names and literals are replaced. `--min-nodes` drops forms smaller than that before comparison.

Default text output for the invoice and receipt from dry4clj. They differ by one extra binding:

```text
DUPLICATE score=0.89
  src/billing/invoice.clj:3-13
  src/billing/receipt.clj:3-14
```

`.metrics/dry.edn` is the same report dry4clj prints as EDN, with the language added:

```clojure
{:candidates
 [{:score 0.890909090909
   :language "clojure"
   :left {:file "src/billing/invoice.clj", :start-line 3, :end-line 13}
   :right {:file "src/billing/receipt.clj", :start-line 3, :end-line 14}
   :left-nodes 158
   :right-nodes 166}]}
```

## What each language compares

| Language | Candidate | Left out |
| --- | --- | --- |
| Clojure | every top-level form except `ns` | reader-conditional branches other than `:clj` |
| Java | methods with a body | constructors, abstract methods, methods inside anonymous or local classes |
| Go | functions and methods with a body | function literals stay inside the enclosing function |
| TypeScript | functions, methods, and top-level arrow functions | callbacks nested inside another function |
| JavaScript | functions, generator functions, methods, class-field functions, and top-level arrow functions, function assignments, and default exports | callbacks passed to a call (top-level or nested), function values in object literals (`key: function`), and functions inside another function |
| Rust | functions and methods with a body | test code, and closures |
| Python | functions and methods | functions nested inside another function |
| C# | methods, constructors, destructors, operators, and accessors with a body; properties and indexers with their own `=>` body | bodiless members, test projects, and local functions and lambdas, which stay inside their member |

Rust test code is a function in a `mod tests`, or one that has a test attribute or sits in a `mod`, `impl`, or file that has one. A test attribute is `#[test]` or any path ending in `test` (`#[tokio::test]`), `#[rstest]`, `#[test_case]`, `#[test_matrix]`, `#[proptest]`, `#[property_test]`, `#[wasm_bindgen_test]`, `#[quickcheck]`, or a `cfg` that holds only in a test build (`#[cfg(test)]`, `#[cfg(all(test, ...))]`, and an inner `#![cfg(test)]`). `#[cfg(not(test))]` and `#[cfg(any(test, ...))]` are not. A module file that every crate root reaches only through test code, such as `src/checks.rs` after `#[cfg(test)] mod checks;` in `src/lib.rs`, is left out too. dryer follows `mod x;` from `src/lib.rs`, `src/main.rs`, and `src/bin/` by rustc's rules. A bare `mod tests;` counts as test code by its name, although rustc compiles that file in a normal build. This is the same rule crapper uses.

A `.cs` file's project is the nearest folder at or above it that holds a `.csproj`. The project is a test project when its folder's name ends in `Tests` or has a dot-separated part `Test` or `Tests`, such as `App.Tests`, `App.UnitTests`, or `App.Test.Unit`. It is one too when its `.csproj` sets `<IsTestProject>true</IsTestProject>`, uses the `MSTest.Sdk` project SDK, or has a PackageReference to Microsoft.NET.Test.Sdk, NUnit, xunit, xunit.v3, MSTest, or MSTest.TestFramework. A test project's `.cs` files are skipped unless you name them, and so are those in any C# project's `bin/` and `obj/`. This is the rule crapper and skillflow's measure use.

Clojure reader conditionals keep the `:clj` branch, as dry4clj does. Syntax-quote is kept as a `syntax-quote` form rather than expanded.

A missing or unreadable Clojure form is reported on stderr. Forms read before it are still compared. The run exits `0` after a report, `1` on a usage error, and `2` on an unknown `--format`.

## Development

```bash
python3 -m venv .venv
.venv/bin/pip install -e '.[dev]'
.venv/bin/pytest
```
