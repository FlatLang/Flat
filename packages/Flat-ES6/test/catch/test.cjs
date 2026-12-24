// From the repo root with an isolated Java compiler and local ES6 backend:
// airship --use-links -f packages/Flat-ES6/test/catch --flatc-runtime java --flatc-jar "$PWD/packages/Flat/target/flatc.jar" install probe -t es6
// node packages/Flat-ES6/test/catch/test.cjs
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');

function run(native, status, stdout, stderr) {
    const result = spawnSync(process.execPath, [require.resolve('./dist/es6/probe.js')], {
        env: { ...process.env, CATCH_NATIVE: native }, encoding: 'utf8'
    });
    if (result.error) throw result.error;
    assert.equal(result.status, status, result.stderr);
    assert.equal(result.stderr, stderr);
    assert.equal(result.stdout, stdout);
}

run('0', 0, 'flat-caught\n', '');
run('1', 1, '', 'native-failure\n');
