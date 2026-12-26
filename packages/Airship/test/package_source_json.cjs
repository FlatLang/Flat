// Exercise the real JSON boxes and flat_null in the Java-bootstrap ES6 bundle.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

function check(PackageSource, JsonDeserializer, FlatString, none) {
    const string = FlatString.construct5;
    const parse = value => JsonDeserializer.fromJsonValue(value);
    const init = PackageSource.__init0;
    let delegations = 0;
    PackageSource.__init0 = function (...args) {
        delegations++;
        return init.apply(this, args);
    };
    const fields = ['excluded', 'defaultExports', 'dependencies', 'bin'];
    function load(json, error) {
        const map = parse(json);
        const reads = [];
        const get = map.get;
        map.get = function (key) {
            reads.push(key.chars.data);
            return get.call(this, key);
        };
        delegations = 0;
        const construct = () => PackageSource.construct1(none, string('main'), map);
        if (error) {
            assert.throws(construct, e => e.message.chars.data === error);
            assert.equal(delegations, 0);
            return;
        }
        const source = construct();
        assert.equal(delegations, 1);
        assert.deepEqual(reads.filter(key => fields.includes(key)), fields);
        return source;
    }
    function empty(json) {
        const p = load(json);
        assert.deepEqual([p.excludedSources.count, p.defaultExports.count,
            p.dependencies.count, p.binaries.count], [0, 0, 0, 0]);
    }
    empty({});
    empty({ excluded: null, defaultExports: null, dependencies: null, bin: null });
    empty({ excluded: [], defaultExports: [], dependencies: {}, bin: {} });
    for (const value of [false, 0, '']) {
        load({ excluded: value }, 'Invalid package excluded: expected an array');
        load({ defaultExports: value }, 'Invalid package defaultExports: expected an array');
        load({ dependencies: value }, 'Invalid package dependencies: expected an object');
    }
    for (const bin of [false, 0, []]) empty({ bin });
    for (const bin of ['', 'tool']) {
        const p = load({ bin });
        assert.equal(p.binaries.count, 1);
        assert.equal(p.binaries.get(0).name.chars.data, bin);
        assert.equal(p.binaries.get(0).value, none);
    }
    const p = load({ excluded: ['a'], defaultExports: ['x'], dependencies: { path: 'local' },
        bin: { cmd: 'run.js' } });
    assert.equal(p.excludedSources.get(0).location.chars.data, 'a');
    assert.equal(p.defaultExports.get(0).location.chars.data, 'x');
    assert.equal(p.dependencies.get(0).path.chars.data, 'path');
    assert.equal(p.binaries.get(0).value.chars.data, 'run.js');
}

const file = path.resolve(process.argv[2] || path.join(__dirname, '../dist/test.js'));
const source = fs.readFileSync(file, 'utf8');
const entry = 'Airship_TestSuite.main(flat_main_args);';
assert.equal(source.split(entry).length, 2);
const bundle = new module.constructor(file, module);
bundle.filename = file;
bundle.paths = module.paths;
bundle.exports = check;
bundle._compile(source.replace(entry, 'module.exports(PackageSource, JsonDeserializer, FlatString, flat_null);'), file);
