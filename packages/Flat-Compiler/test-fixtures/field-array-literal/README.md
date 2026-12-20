# Array literal assigned to an instance field

From the repository root, with a built Flat CLI:

```sh
d=packages/Flat-Compiler/test-fixtures/field-array-literal
out=$(mktemp -d)
node packages/Flat-Compiler/dist/es6/index.js "$d/Array.flat" "$d/Main.flat" -target es6 -main probe/Main -o "$out/main.js" && node "$out/main.js"
```

Expected: `true 1` (replace the array rather than mutate the previous object).
The direct assignment currently fails with `Method Main.replace token 17: Field assignment type mismatch` in either source order. As a diagnostic control, replacing the assignment with `let String[] next = [item]; values = next` supplies the literal target at local initialization and prints `true 1` in both orders. Neither a property setter nor nullable storage is required to reproduce the failure.
