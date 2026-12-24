// node packages/Airship/test/init_cli.cjs [path to built airship.js]
const assert = require('node:assert/strict');
const { spawn, spawnSync } = require('node:child_process');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const test = require('node:test');
const cli = path.resolve(process.argv[2] || path.join(__dirname, '../dist/airship.js'));

function sandbox(t) {
    const root = fs.mkdtempSync(path.join(os.tmpdir(), 'airship.init-'));
    t.after(() => fs.rmSync(root, { recursive: true, force: true }));
    const cwd = path.join(root, 'empty');
    fs.mkdirSync(cwd);
    return { cwd, env: { ...process.env, HOME: root, FLAT_HOME: root } };
}

async function init(options, mainClass = 'HelloWorld') {
    const child = spawn(process.execPath, [cli, 'init', 'HelloWorld'], { ...options, timeout: 30000 });
    // Each readline question owns a new interface. Send one answer per prompt.
    const answers = ['', 'y', '', 'Flat Hello World program', 'Your Name', '', '', mainClass, 'y', 'y', ''];
    let log = '', pending = '';
    child.stderr.on('data', chunk => { log += chunk; });
    child.stdout.on('data', chunk => {
        log += chunk;
        pending += chunk;
        if (pending.endsWith(': ') && answers.length) {
            child.stdin.write(answers.shift() + '\n');
            if (!answers.length) child.stdin.end();
            pending = '';
        }
    });
    const [code] = await require('node:events').once(child, 'close');
    assert.equal(code, 0, log);
    assert.equal(answers.length, 0, log);
    const root = path.join(options.cwd, 'HelloWorld');
    const read = file => fs.readFileSync(path.join(root, file), 'utf8').replace(/\r\n/g, '\n');
    const { main, test } = JSON.parse(read('flat.json')).sources;
    const className = path.posix.basename(mainClass);
    assert.equal(main.mainClass, mainClass);
    assert.equal(test.mainClass, `${mainClass}_TestSuite`);
    assert.match(read(`src/${mainClass}.flat`), /public static main\(String\[\] args\)/);
    const source = read(`src/${mainClass}_Test.flat`);
    assert.ok(source.includes(`import ${mainClass}\n`), source);
    assert.ok(source.includes(`let ${className}? value = ${className}()`), source);
    assert.match(source, /expect\(value\)\.toNotBe\(null\)/);
    const suite = read(`src/${mainClass}_TestSuite.flat`);
    assert.equal(suite.match(/\[TestSuite \[\s*(\w+)\s*\]\]/)?.[1], `${className}_Test`);
    const workflow = read('.github/workflows/test.yml');
    assert.match(workflow, /name: Test HelloWorld/);
    assert.match(workflow, /^ +uses: actions\/cache@v4$/m);
    assert.ok(workflow.includes('key: ${{ runner.os }}-build-${{ env.cache-name }}'));
    assert.deepEqual(workflow.match(/node airship\.js .+/g), [
        'node airship.js install test -t es6',
        'node airship.js run test -t es6',
    ]);
}

test('init creates the documented project from an empty directory', t => init(sandbox(t)));

test('init uses the imported class name for a namespaced test', t => init(sandbox(t), 'example/app/Greeter'));

test('suite generation under a dotted parent with an existing project', async t => {
    const options = sandbox(t);
    fs.writeFileSync(path.join(options.cwd, 'flat.json'), JSON.stringify({ name: 'Parent', sources: { main: { source: 'src' } } }));
    fs.mkdirSync(path.join(options.cwd, 'HelloWorld'));
    await init(options);
});

test('install still rejects a missing manifest', t => {
    const options = sandbox(t);
    const result = spawnSync(process.execPath, [cli, 'install'], { ...options, encoding: 'utf8', timeout: 30000 });
    assert.equal(result.status, 1);
    assert.match(result.stdout + result.stderr, /ENOENT.*flat\.json/);
    assert.deepEqual(fs.readdirSync(options.cwd), []);
});
