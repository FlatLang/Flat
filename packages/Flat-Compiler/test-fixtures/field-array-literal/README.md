# Array literal assigned to an instance field

From the repository root, with a built Flat CLI:

```sh
d=packages/Flat-Compiler/test-fixtures/field-array-literal
out=$(mktemp -d)
node packages/Flat-Compiler/dist/es6/index.js "$d/Array.flat" "$d/Main.flat" -target es6 -main probe/Main -o "$out/main.js" && node "$out/main.js"
```

Expected: `true 1` (replace the array rather than mutate the previous object).
`test/test_field_array_literal.py` runs both source orders and checks that incompatible elements are rejected at their own source ranges without emitting JavaScript.
