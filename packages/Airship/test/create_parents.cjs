// Run after Airship install test -t es6. Keep the built suite intact on disk.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const Module = require('node:module');
const os = require('node:os');
const path = require('node:path');
const test = require('node:test');

// The bundle doesn't export its classes. Register tests in place of main, after
// static initialization, and fail closed if the generated entry point changes.
const filename = path.resolve(process.argv[2] || path.join(__dirname, '../dist/test.js'));
const source = fs.readFileSync(filename, 'utf8');
const entry = 'Airship_TestSuite.main(flat_main_args);';
assert.equal(source.split(entry).length, 2, 'expected one Airship test entry point');
const bundle = source.replace(entry,
    'module.exports.register(CreateService, File, FileWriter, FlatString, FlatArray, flat_null, ExecutionFailureException);');
const loaded = new Module(filename, module);
loaded.filename = filename;
loaded.exports.register = register;
loaded._compile(bundle, filename);

function register(CreateService, File, FileWriter, FlatString, FlatArray, none, Failure) {
    const string = FlatString.construct5;
    for (const [method, suffix] of [
        ['createTestingSuite2', '_TestSuite.flat'],
        ['createTest2', '_Test.flat'],
        ['writeMainClassFile', '.flat'],
        ['createPipeline', '.yml'],
    ]) {
        test(`${method}: check the parent once before creating files`, async t => {
            const root = fs.mkdtempSync(path.join(os.tmpdir(), 'airship-parents-'));
            t.after(() => fs.rmSync(root, { recursive: true, force: true }));
            const service = Object.create(CreateService.prototype);
            const directory = File.construct1(string(root));
            const name = 'pkg/Example';
            const pipeline = method === 'createPipeline';
            const target = path.join(root, pipeline ? '' : 'src', name + suffix);
            service.airship = {
                _js_package: { accessor_testSource: () => ({}) }, packageLocation: directory, target: string('es6'),
            };
            const run = () => pipeline
                ? service.createPipeline(FlatArray.jsStringArrayToFlatArray([name + suffix]))
                : service[method](directory, string(name));
            const getParent = File.prototype.getParent;
            const parent = t.mock.method(File.prototype, 'getParent', () => none);
            const mkdir = t.mock.method(File.prototype, 'mkdirs');
            const writer = t.mock.method(FileWriter, 'construct0');
            const counts = () => [parent, mkdir, writer].map(fn => fn.mock.callCount());

            const prefix = pipeline ? 'Pipeline file' : 'File';
            await assert.rejects(run(), error => error instanceof Failure &&
                error.message.chars.data.startsWith(`${prefix} has no parent directory: `) &&
                error.message.chars.data.endsWith(name + suffix));
            assert.deepEqual(counts(), [1, 0, 0]);
            assert.deepEqual(fs.readdirSync(root), []);
            if (pipeline) return; // Pipeline has its own guard, not a class template.

            parent.mock.mockImplementation(getParent);
            await run();
            assert.deepEqual(counts(), [2, 1, 1]);
            assert.match(fs.readFileSync(target, 'utf8'), /^package pkg\b/);

            fs.writeFileSync(target, 'keep');
            await run();
            assert.deepEqual(counts(), [method === 'writeMainClassFile' ? 2 : 3, 1, 1]);
            assert.equal(fs.readFileSync(target, 'utf8'), 'keep');
        });
    }
}
