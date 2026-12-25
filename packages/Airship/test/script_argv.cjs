// Run against the Java-bootstrap Airship test bundle without starting its suite.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

async function check({ RunScriptService, JsonDeserializer, FlatString, FlatConsole,
    AirshipProcess, InvalidScriptException, ExecutionFailureException }) {
    const parse = text => JsonDeserializer.construct().parseArray1(FlatString.construct5(text));
    const cwd = FlatString.construct5('/package dir');
    const rejection = Error('process rejected');
    const suffix = ['literal ; $HOME', '--', 'repeat', 'repeat'];
    AirshipProcess.executeShell = () => assert.fail('unexpected shell');
    async function run(json, expected, { debug = false, quiet = false, status = 0, error } = {}) {
        const events = [];
        const commands = parse(json);
        const forwarded = parse(JSON.stringify(suffix));
        const scripts = {
            containsKey: () => true,
            get() { events.push('read'); return commands; },
        };
        const service = Object.create(RunScriptService.prototype);
        service.airship = {
            _js_package: { scripts }, debug,
            get packageLocation() { events.push('cwd'); return { location: cwd }; },
            cliArgs: { propagationArgs: { get values() { events.push('forward'); return forwarded; } } },
        };
        service.cliArgs = { quietArg: { get enabled() { events.push('quiet'); return quiet; } } };
        FlatConsole.writeLine1 = line => events.push(line.chars.data);
        AirshipProcess.execute = async (argv, dir, silent) => {
            assert.equal(dir, cwd);
            assert.equal(silent, quiet);
            events.push(argv.data.map(arg => arg.chars.data));
            await Promise.resolve();
            if (error === rejection) throw rejection;
            events.push(status);
            return status;
        };
        const result = service.runScript(FlatString.construct5('test'));
        if (error === rejection) await assert.rejects(result, e => e === rejection);
        else if (error) {
            const type = status ? ExecutionFailureException : InvalidScriptException;
            await assert.rejects(result, e => e instanceof type && e.message.chars.data === error);
        } else await result;
        assert.deepEqual(events, ['cwd', 'read', ...expected]);
        assert.deepEqual(forwarded.data.map(arg => arg.chars.data), suffix);
        console.log('ok', json, { debug, quiet, status });
    }
    await run('[]', []);
    await run('[[]]', [], { error: "Script command 'test' contains an empty argv command" });
    const invalid = "Script command 'test' contains a non-string argv element";
    for (const value of [null, false, 7, {}, ['nested']]) {
        await run(JSON.stringify([['first', value], ['never']]), [], { error: invalid });
    }
    await run('[[null]]', [], { debug: true, error: invalid });
    const first = ['forward', 'quiet', ['tool', '', 'a b', 'null', ...suffix]];
    const pair = '[["tool","","a b","null"],["second"]]';
    await run(pair, [...first, 0, 'forward', 'quiet', ['second', ...suffix], 0], { quiet: true });
    await run('[["tool","","a b","null"],[false]]', [...first, 0], { error: invalid });
    await run(pair, [...first, 7], { status: 7, error: 'Script exited with exit code 7' });
    await run(pair, first, { error: rejection });
    await run('[["tool","a b"]]', ['forward', 'tool "a b" "literal ; $HOME" -- repeat repeat'], { debug: true });
}

const file = path.resolve(__dirname, '../dist/test.js');
const source = fs.readFileSync(file, 'utf8');
const entry = 'Airship_TestSuite.main(flat_main_args);';
assert.equal(source.split(entry).length, 2);
const bundle = new module.constructor(file, module);
bundle.filename = file;
bundle.paths = module.paths;
bundle.exports = check;
bundle._compile(source.replace(entry, `module.exports({ RunScriptService, JsonDeserializer, FlatString,
    FlatConsole, AirshipProcess, InvalidScriptException, ExecutionFailureException })
    .catch(error => { console.error(error); process.exitCode = 1; });`), file);
