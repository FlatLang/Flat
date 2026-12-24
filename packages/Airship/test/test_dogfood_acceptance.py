#!/usr/bin/env python3
"""Receipt-only tests: no compiler, Airship, Java, subprocess, or network execution."""
import copy
import json
from pathlib import Path
import tempfile
import unittest

from unittest import mock
import dogfood_acceptance as gate


class AcceptanceTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()
        self.stages = self.root / 'bootstrap'
        (self.stages / 'stage2').mkdir(parents=True)
        self.sources = {'packages/Flat-Core/flat.json': '1' * 64,
                        'packages/Flat-Core/src/Input.flat': '2' * 64}
        self.tools = {name: '3' * 64 for name in gate.bootstrap.PRODUCTS}
        self.write(self.stages / 'sources.json', self.sources)
        self.write(self.stages / 'acceptance.json', {'schema': 2, 'status': 'passed'})
        for number in range(3):
            workspace = self.stages / f'stage{number}/workspace'
            for name in self.tools:
                path = workspace / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text('// generated tool\n')
                self.tools[name] = gate.bootstrap.digest(path)
            commands = []
            for suite in gate.SUITES:
                for operation in ('install', 'run'):
                    commands.append({'argv': ['node', 'airship.js', '-f', '/snapshot/packages/' + suite,
                                               operation, 'test'], 'status': 'passed',
                                     'runner_sha256': '1' * 64, 'compiler_sha256': '2' * 64,
                                     'log_sha256': '3' * 64})
            directory = self.stages / f'stage{number}'
            (directory / 'logs').mkdir()
            journal = directory / 'admissions.jsonl'
            journal.write_text('{}\n')
            for index, command in enumerate(commands, 1):
                log = directory / f'logs/{index:02d}.log'
                log.write_text('passed\n')
                command['log_sha256'] = gate.bootstrap.digest(log)
            self.write(self.stages / f'stage{number}/manifest.json', {
                'schema': 2, 'stage': number, 'status': 'passed', 'products': self.tools,
                'runtime': 'java' if number == 0 else 'flat',
                'compiler_selection': 'reviewed-java-seed' if number == 0 else 'explicit-generated-script',
                'commands': commands, 'admissions_sha256': gate.bootstrap.digest(journal)})
        self.options = {'target': 'es6', 'flatc_runtime': 'flat'}
        self.dependencies = {'packages/Flat-Core/flat.json': '1' * 64}
        self.run = {'exit_status': 0, 'argv': ['/pinned/node', '/stage2/airship.js', 'run', 'test'],
                    'log': self.reference('execution.log', 'assertion passed\n'),
                    'diagnostics': self.reference('diagnostics.json', '[]\n'),
                    'subprocess_journal': self.reference('journal.jsonl', json.dumps({
                        'decision': 'allow', 'command': '/pinned/node', 'args': ['/generated/test.js']}) + '\n'),
                    'artifacts': {'test.js': self.reference('test.js', '// generated\n')},
                    'assertions': ['runtime assertion observed'], 'java_invocations': 0}
        self.value = {'schema': 1, 'status': 'passed',
                      'source_manifest_sha256': gate.bootstrap.digest(self.stages / 'sources.json'),
                      'tools': self.tools, 'options': self.options,
                      'options_sha256': gate.fingerprint(self.options), 'dependencies': self.dependencies,
                      'core': dict(copy.deepcopy(self.run), production_inputs=True, package='Flat-Core',
                                   assertions=['Double.equals(Object)']),
                      'suites': {suite: copy.deepcopy(self.run) for suite in gate.SUITES},
                      'incremental': {}, 'schedules': [], 'lifecycle': copy.deepcopy(self.run)}
        for name in gate.SCENARIOS:
            sources = dict(self.sources)
            if name == 'changed':
                sources['packages/Flat-Core/src/Input.flat'] = '5' * 64
            if name == 'removed':
                del sources['packages/Flat-Core/src/Input.flat']
            self.value['incremental'][name] = {
                'sources': sources, 'source_manifest_sha256': gate.fingerprint(sources),
                'options_sha256': self.value['options_sha256'], 'tools': self.tools,
                'dependencies': self.dependencies, 'incremental': copy.deepcopy(self.run),
                'clean': copy.deepcopy(self.run), 'reused_cache': name == 'warm'}
        for workers, order in ((1, 'forward'), (4, 'reverse')):
            self.value['schedules'].append(dict(copy.deepcopy(self.run), concurrency=workers,
                                                completion_order=order, controlled=True))
        self.value['lifecycle'].update(dict.fromkeys((
            'backpressure', 'capacity_limit', 'bounded_in_flight', 'unrelated_progress',
            'failure_isolation', 'cancellation_observed', 'children_reaped', 'temporary_outputs_removed'), True))

    def write(self, path, value):
        path.write_text(json.dumps(value))

    def reference(self, name, text):
        path = self.root / name
        path.write_text(text)
        return {'path': name, 'sha256': gate.bootstrap.digest(path)}

    def validate(self):
        path = self.root / 'evidence.json'
        self.write(path, self.value)
        return gate.validate_evidence(path, gate.bootstrap.digest(path), self.stages)

    def test_watchdog_fixture_never_promotes_to_production_lifecycle(self):
        scenarios = []
        for name in ('cancel', 'timeout'):
            reference = self.reference(name + '.log', 'fixture reached ready gate')
            scenarios.append(dict.fromkeys(('ready_observed', 'wait_completed', 'child_reaped',
                'process_group_absent', 'temporary_output_existed_before_cleanup', 'temporary_outputs_removed'), True))
            scenarios[-1].update(scenario=name, termination_reason=name, pid=123, exit_code=-15,
                argv=['/pinned/python', '-I', '-c', 'fixture'], log=reference['path'], log_sha256=reference['sha256'])
        value = {'schema': 1, 'scope': 'watchdog-fixture-only', 'status': 'observed',
                 'production_compiler_executed': False, 'children_reaped': True,
                 'temporary_outputs_removed': True, 'python': '/pinned/python',
                 'python_sha256': 'a' * 64, 'scenarios': scenarios}
        path = self.root / 'subprocess-cleanup.json'
        self.write(path, value)
        parsed = gate.watchdog_capability(path)
        self.assertFalse(parsed['production_lifecycle_satisfied'])
        self.assertFalse(parsed['production_compiler_executed'])
        for key, changed in (('production_compiler_executed', True), ('scope', 'production-compiler')):
            original = value[key]
            value[key] = changed
            self.write(path, value)
            with self.assertRaisesRegex(ValueError, 'cannot claim'):
                gate.watchdog_capability(path)
            value[key] = original
        value['scenarios'][1]['process_group_absent'] = False
        self.write(path, value)
        with self.assertRaisesRegex(ValueError, 'Incomplete'):
            gate.watchdog_capability(path)
        value['scenarios'][1]['process_group_absent'] = True
        self.write(path, value)
        (self.root / 'cancel.log').write_text('changed')
        with self.assertRaisesRegex(ValueError, 'changed evidence'):
            gate.watchdog_capability(path)

    def test_actual_diagnostic_batch_completeness_and_revision_binding(self):
        log = self.root / 'batch.log'
        batch = {'schema': 'flat.compiler.diagnostics.v1', 'revision': 'sha256:' + '1' * 64,
                 'complete': True, 'records': []}
        log.write_text(json.dumps(batch) + '\n')
        persistent = [{'inputFingerprint': batch['revision']}]
        records = gate.diagnostic_batches(log, self.root, persistent)
        commands = [{'compiler_invocations': 1, 'diagnostic_batches': records,
                     'persistent': [{'reused': True}], 'compiler_sessions': []}]
        self.assertTrue(gate.semantic_diagnostics(commands)['complete'])
        with self.assertRaisesRegex(ValueError, 'revision'):
            gate.diagnostic_batches(log, self.root, [])
        records[0]['complete'] = False
        self.assertFalse(gate.semantic_diagnostics(commands)['complete'])

    def test_actual_lifecycle_measurements_do_not_claim_child_cleanup(self):
        value = {'schema': 'flat.compiler.lifecycle.v1', 'scenario': 'cancel', 'concurrency': 3,
                 'activeCapacity': 3, 'retainedCapacity': 4, 'peakActive': 3, 'peakRetained': 4,
                 'enteredCount': 3, 'settledCount': 3, 'activeAfter': 0, 'inFlightAfter': 0,
                 'retainedSourcesAfter': 0, 'retainedCodeCharactersAfter': 0, 'pendingArtifactSendsAfter': 0,
                 'cleanupWaitSamples': 3, 'executorActiveAfter': 0, 'executorQueuedAfter': 0,
                 'unrelatedArtifactsBeforeFirstSettlement': None, 'pendingArtifactSendsAtPressure': None,
                 'bufferedArtifactsAtPressure': None, 'artifactBackpressure': False, 'cancelled': True,
                 'cleanupSettled': True, 'settlementOrder': ['Value2.flat', 'Value1.flat', 'Value0.flat'],
                 'unobserved': ['children_reaped', 'temporary_outputs_removed']}
        log = self.root / 'lifecycle.log'
        log.write_text(json.dumps(value) + '\n')
        self.assertEqual(gate.lifecycle_records(log), [value])
        value['peakActive'] = 4
        log.write_text(json.dumps(value) + '\n')
        with self.assertRaisesRegex(ValueError, 'capacity violation'):
            gate.lifecycle_records(log)
        value['peakActive'] = 3
        value['unobserved'] = []
        log.write_text(json.dumps(value) + '\n')
        with self.assertRaisesRegex(ValueError, 'cannot claim'):
            gate.lifecycle_records(log)

    def test_semantic_diagnostics_normalize_only_source_roots_preserving_order_and_ranges(self):
        span = {'startLine': 2, 'startColumn': 3, 'endLine': 2, 'endColumn': 8,
                'startTokenIndex': 4, 'endTokenIndex': 6}
        left = [{'code': 'type.invalid', 'message': 'invalid call', 'source': '/cold/packages/P/Input.flat', 'range': span}]
        right = [dict(left[0], source='/warm/packages/P/Input.flat')]
        a = gate.normalize_diagnostics(left, Path('/cold'))
        b = gate.normalize_diagnostics(right, Path('/warm'))
        self.assertEqual(a, b)
        self.assertNotEqual(a, gate.normalize_diagnostics([dict(right[0], code='type.other')], Path('/warm')))
        modified = dict(span, endColumn=9)
        self.assertNotEqual(a, gate.normalize_diagnostics([dict(right[0], range=modified)], Path('/warm')))
        with self.assertRaisesRegex(ValueError, 'outside'):
            gate.normalize_diagnostics(left, Path('/warm'))

    def test_missing_and_warm_diagnostics_are_not_assumed_empty(self):
        self.assertFalse(gate.semantic_diagnostics([])['complete'])
        commands = [{'compiler_invocations': 1, 'compiler_sessions': [{'diagnosticCount': 0, 'cancelled': False}],
                     'persistent': [{'reused': False}]}]
        self.assertEqual(gate.semantic_diagnostics(commands)['records'], [])
        commands[0]['persistent'][0]['reused'] = True
        self.assertFalse(gate.semantic_diagnostics(commands)['complete'])
        commands[0]['persistent'][0]['reused'] = False
        commands[0]['compiler_sessions'][0]['diagnosticCount'] = 1
        self.assertFalse(gate.semantic_diagnostics(commands)['complete'])

    def test_persistent_cli_records_bind_tool_and_actual_invalidation(self):
        value = {'schema': 'flat.compiler.incremental.v1', 'scope': 'persistent-cli-package',
                 'reused': True, 'reason': 'exact-hit', 'manifestPublished': False,
                 'unchangedSources': 2, 'changedSources': 0, 'addedSources': 0, 'removedSources': 0,
                 'toolFingerprint': 'sha256:' + 'a' * 64, 'inputFingerprint': 'sha256:' + 'b' * 64}
        log = self.root / 'persistent.log'
        log.write_text(json.dumps(value) + '\n')
        records = gate.persistent_records(log, 'a' * 64)
        measured = {'commands': [{'persistent': records}]}
        self.assertTrue(gate.incremental_observation('warm', measured)['proven'])
        self.assertFalse(gate.incremental_observation('changed', measured)['proven'])
        with self.assertRaisesRegex(ValueError, 'different compiler'):
            gate.persistent_records(log, 'c' * 64)

    def test_persistent_metadata_is_retained_but_not_program_equivalence(self):
        workspace = self.root / 'metadata'
        dist = workspace / 'packages/Flat-Core/dist'
        dist.mkdir(parents=True)
        (dist / 'test.js').write_text('generated')
        before = gate.output_inventory(workspace, 'Flat-Core')
        (dist / 'test.js.flat-incremental.json').write_text('{"physical":"location"}')
        self.assertEqual(before, gate.output_inventory(workspace, 'Flat-Core'))

    def test_actual_compiler_evidence_lines_are_parsed_without_invented_observations(self):
        record = {'schema': 'flat.compiler.session.v1', 'sourceCount': 2, 'artifactCount': 1,
                  'diagnosticCount': 0, 'cancelled': True, 'cleanupSettled': True,
                  'peakActiveSources': 1, 'peakRetainedSources': 2,
                  'peakActiveSourceReads': 0, 'peakRetainedSourceReads': 0,
                  'reuse': {'scope': 'exact-in-process-package', 'reused': False, 'reason': 'cold',
                            'unchangedSources': 0, 'changedSources': 0, 'addedSources': 2,
                            'removedSources': 0, 'toolFingerprint': 'test-tool'}}
        log = self.root / 'compiler.log'
        log.write_text('ordinary test output\n' + json.dumps(record) + '\n')
        self.assertEqual(gate.compiler_session_records(log), [record])
        record['sourceCount'] = True
        log.write_text(json.dumps(record) + '\n')
        with self.assertRaisesRegex(ValueError, 'session count'):
            gate.compiler_session_records(log)

    def test_read_concurrency_replays_only_observed_compiler_command(self):
        workspace = self.root / 'probe'
        dist = workspace / 'packages/Flat-Core/dist'
        dist.mkdir(parents=True)
        (dist / 'test.js').write_text('generated')
        logs = self.root / 'logs'
        logs.mkdir()
        journal = self.root / 'probe.jsonl'
        journal.write_text(json.dumps({'decision': 'allow', 'command': '/node', 'args': ['/flatc.js']}) + '\n')
        context = {'workspace': workspace, 'directory': self.root, 'journal': journal, 'env': {},
                   'commands': [{'compiler_argv': ['/node', '/flatc.js', 'src', '-target', 'es6',
                                                    '-threads', '8', '-o', 'dist/test.js']}]}
        def run(argv, cwd, env, log, journal, **kwargs):
            log.write_text('compiled')
        with mock.patch.object(gate.bootstrap, 'run_command', side_effect=run):
            results = gate.read_concurrency_probe(context, 'Flat-Core', {}, None, 10)
        self.assertEqual([result['threads'] for result in results], [1, 2])
        self.assertTrue(all(result['controlled_completion_order'] is None for result in results))
        for result in results:
            self.assertEqual(result['argv'].count('-threads'), 1)

    def test_production_mutation_paths_stay_in_owned_snapshot(self):
        name = 'packages/Flat-Core/src/Input.flat'
        self.assertEqual(gate.mutation_path(name, 'Flat-Core', self.sources), name)
        for invalid in ('packages/Airship/src/Test.flat', '../escape',
                        'packages/Flat-Core/src/FlatCore_TestSuite.flat'):
            with self.subTest(path=invalid), self.assertRaises(ValueError):
                gate.mutation_path(invalid, 'Flat-Core', self.sources)

    def test_output_inventory_includes_stale_files_for_equivalence(self):
        workspace = self.root / 'work'
        dist = workspace / 'packages/Flat-Core/dist/es6'
        dist.mkdir(parents=True)
        (dist / 'test.js').write_text('generated')
        first = gate.output_inventory(workspace, 'Flat-Core')
        (dist / 'stale.js').write_text('obsolete')
        self.assertNotEqual(first, gate.output_inventory(workspace, 'Flat-Core'))

    def test_real_execution_uses_explicit_stage2_tools_and_admissions(self):
        directory = self.root / 'production'
        workspace = directory / 'workspace'
        package = workspace / 'packages/Flat-Core'
        package.mkdir(parents=True)
        (directory / 'logs').mkdir()
        runner = directory / 'airship.js'
        compiler = directory / 'flatc.js'
        node = directory / 'node'
        for path in (runner, compiler, node):
            path.write_text('pinned tool')
        journal = directory / 'admissions.jsonl'
        context = {'directory': directory, 'workspace': workspace, 'runner': runner, 'compiler': compiler,
                   'journal': journal, 'commands': [], 'env': {}, 'policy': {
                       'airshipSha256': gate.bootstrap.digest(runner), 'seedSha256': gate.bootstrap.digest(compiler)}}
        seeds = {'node': (node, gate.bootstrap.digest(node))}
        def execute(argv, cwd, env, log, admission, **kwargs):
            self.assertIn('cleanup_observation', kwargs)
            kwargs['cleanup_observation'].update(pid=42, exit_code=0, wait_completed=True,
                                                 child_reaped=True, process_group_absent=True)
            log.write_text('executed')
            script = compiler
            if 'install' in argv:
                output = package / 'dist/es6/test.js'
                output.parent.mkdir(parents=True)
                output.write_text('// actual generated test stand-in for orchestration unit test')
            else:
                script = package / 'dist/es6/test.js'
            with admission.open('a') as out:
                out.write(json.dumps({'decision': 'allow', 'command': str(node), 'args': [str(script)]}) + '\n')
        with mock.patch.object(gate.bootstrap, 'run_command', side_effect=execute) as run:
            result = gate.execute_production(context, 'Flat-Core', seeds, None, 20)
        self.assertEqual(result['status'], 'passed')
        for observed in result['commands']:
            self.assertEqual(gate.command_cleanup(self.root, observed)['process']['pid'], 42)
            self.assertEqual(observed['temporary_outputs_after'], [])
        self.assertIsNone(result['reuse_observed'])
        self.assertIsNone(result['summary'])
        self.assertEqual(run.call_count, 2)
        command = run.call_args_list[0].args[0]
        self.assertIn('--flatc-script', command)
        self.assertIn(str(compiler), command)
        self.assertIn('--flatc-runtime', command)

    def lifecycle_sample(self, scenario='package-forward', concurrency=3):
        order = ['Value0.flat', 'Value1.flat', 'Value2.flat', 'Value3.flat']
        if scenario == 'package-reverse':
            order[:concurrency] = reversed(order[:concurrency])
        return {'schema': 'flat.compiler.lifecycle.v1', 'scenario': scenario,
                'concurrency': concurrency, 'activeCapacity': concurrency,
                'retainedCapacity': concurrency + 1, 'peakActive': concurrency,
                'peakRetained': concurrency, 'enteredCount': 4, 'settledCount': 4,
                'settlementOrder': order, 'activeAfter': 0, 'executorActiveAfter': 0,
                'executorQueuedAfter': 0, 'inFlightAfter': 0, 'retainedSourcesAfter': 0,
                'retainedCodeCharactersAfter': 0, 'pendingArtifactSendsAfter': 0,
                'artifactBackpressure': False, 'cancelled': False, 'cleanupSettled': True,
                'unrelatedArtifactsBeforeFirstSettlement': None,
                'pendingArtifactSendsAtPressure': None, 'bufferedArtifactsAtPressure': None,
                'cleanupWaitSamples': 0, 'unobserved': ['children_reaped', 'temporary_outputs_removed']}

    def test_lifecycle_measurements_close_only_their_actual_scope(self):
        log = self.root / 'lifecycle.log'
        samples = [self.lifecycle_sample(concurrency=1), self.lifecycle_sample(),
                   self.lifecycle_sample('package-reverse')]
        log.write_text(''.join(json.dumps(value) + '\n' for value in samples))
        observed = gate.lifecycle_records(log)
        receipt = {'stage2_suites': {'Flat-Compiler': {'commands': [{'lifecycle': observed}]}}}
        result = gate.production_gates(receipt)
        self.assertTrue(result['gates']['controlled-package-schedules'])
        self.assertFalse(result['gates']['compiler-lifecycle-scenarios'])
        self.assertFalse(result['full_acceptance'])
        # Fixture observations and caller-authored broad flags cannot promote scope.
        receipt.update(full_acceptance=True, status='passed', subprocess_cleanup={
            'children_reaped': True, 'temporary_outputs_removed': True},
            watchdog_capability={'status': 'observed'})
        self.assertEqual(gate.production_gates(receipt), result)
        receipt['stage2_suites']['Flat-Compiler']['commands'][0]['lifecycle'].pop()
        self.assertFalse(gate.production_gates(receipt)['gates']['controlled-package-schedules'])

    def test_lifecycle_requires_overlap_and_both_saturated_pressure_runs(self):
        log = self.root / 'pressure.log'
        def gates(samples):
            log.write_text(''.join(json.dumps(sample) + '\n' for sample in samples))
            command = {'lifecycle': gate.lifecycle_records(log)}
            return gate.production_gates({'stage2_suites': {'Flat-Compiler': {'commands': [command]}}})['gates']

        pressure = [dict(self.lifecycle_sample('artifact-backpressure-cancellation', workers),
                         cancelled=True, artifactBackpressure=True, pendingArtifactSendsAtPressure=1,
                         bufferedArtifactsAtPressure=4) for workers in (1, 3)]
        self.assertTrue(gates(pressure)['backpressure-cancellation'])
        for bad in (None, 0, 3):
            with self.subTest(buffered=bad):
                self.assertFalse(gates([pressure[0], dict(pressure[1], bufferedArtifactsAtPressure=bad)])
                                 ['backpressure-cancellation'])
        with self.subTest(missing='parallel'):
            self.assertFalse(gates(pressure[:1])['backpressure-cancellation'])
        with self.assertRaises(ValueError):
            gates([dict(self.lifecycle_sample('package-reverse'), peakActive=1)])

    def test_lifecycle_rejects_bad_capacity_cleanup_and_fake_reverse(self):
        log = self.root / 'lifecycle.log'
        for field, bad in (('peakActive', 4), ('peakRetained', 5), ('activeAfter', 1),
                           ('executorQueuedAfter', 1), ('cleanupSettled', False),
                           ('settledCount', 3), ('concurrency', True),
                           ('unobserved', []), ('settlementOrder', ['Value0.flat'] * 4)):
            sample = self.lifecycle_sample()
            sample[field] = bad
            log.write_text(json.dumps(sample) + '\n')
            with self.subTest(field=field), self.assertRaises(ValueError):
                gate.lifecycle_records(log)
        sample = self.lifecycle_sample('package-reverse')
        sample['settlementOrder'] = self.lifecycle_sample()['settlementOrder']
        log.write_text(json.dumps(sample) + '\n')
        with self.assertRaisesRegex(ValueError, 'settlement order'):
            gate.lifecycle_records(log)

    def driver_log(self, scenario='forward', capacity=1):
        destination = self.root / 'production-test.js'
        arguments = ['src', '-target', 'es6', '-o', destination.name]
        revision = 'sha256:' + 'b' * 64
        events = []
        def event(transition, admitted, settled, active, retained):
            events.append({'schema': 'flat.compiler.source-read-event.v1', 'sequence': len(events) + 1,
                'revision': revision, 'destination': str(destination), 'capacity': capacity,
                'source': 'src/Actual.flat', 'transition': transition,
                'admitted': admitted, 'settled': settled, 'active': active, 'retained': retained})
        event('admitted', 1, 0, 0, 1)
        event('started', 1, 0, 1, 1)
        cancelled = scenario.startswith('cancel-')
        if scenario.startswith('cancel-after-read'):
            event('cancel-readiness-after-read', 1, 0, 1, 1)
        event('settled', 1, 1, 0, 1)
        if not scenario.startswith('cancel-after-read'):
            event('consumed', 1, 1, 0, 0)
        if scenario.startswith('cancel-after-stage'):
            event('cancel-readiness-after-stage', 1, 1, 0, 0)
            events[-1]['source'] = destination.name
        digest = gate.hashlib.sha256()
        for value in events:
            digest.update(json.dumps([value['transition'], value['source']], separators=(',', ':')).encode() + b'\n')
        report = {'schema': 'flat.compiler.source-reads.v1', 'scenario': scenario, 'capacity': capacity,
            'revision': revision, 'destination': str(destination),
            'optionsFingerprint': 'sha256:' + gate.fingerprint(arguments + ['-threads', str(capacity)]),
            'input': {'schema': 'flat.compiler.incremental.v1', 'toolFingerprint': 'sha256:' + 'a' * 64,
                      'inputFingerprint': revision, 'reused': False},
            'admitted': 1, 'settled': 1, 'activeAfter': 0, 'retainedAfter': 0,
            'peakActive': 1, 'peakRetained': 1, 'exitCode': 1 if cancelled else 0,
            'cancellationRequested': cancelled, 'eventDigest': 'sha256:' + digest.hexdigest(),
            'artifactDeliveryFailures': 0, 'manifestDeliveryFailures': 0,
            'session': {'schema': 'flat.compiler.session.v1', 'cancelled': cancelled, 'cleanupSettled': True}}
        batch = {'schema': 'flat.compiler.diagnostics.v1', 'revision': revision,
                 'complete': not cancelled, 'records': []}
        log = self.root / 'production-driver.log'
        def write():
            log.write_text(''.join(json.dumps(value) + '\n' for value in events + [batch, report]))
        write()
        return log, arguments, destination, events, report, batch, write

    def test_production_driver_manifest_declares_acceptance_output_filename(self):
        manifest = Path(__file__).resolve().parents[2] / 'Flat-Compiler/flat.json'
        value = json.loads(manifest.read_text())
        self.assertEqual(value['sources']['production-driver'].get('outFile'), 'production-driver.js',
                         'Ordinary Airship production-driver install must match the acceptance driver destination')

    def test_production_driver_launches_pinned_builder_and_all_real_scenarios(self):
        directory = self.root / 'driver-launch'
        workspace = directory / 'workspace'
        (directory / 'logs').mkdir(parents=True)
        (workspace / 'packages/Flat-Core').mkdir(parents=True)
        (workspace / 'packages/Flat-Compiler').mkdir(parents=True)
        compiler = directory / 'flatc.js'
        node = directory / 'node'
        compiler.write_text('pinned compiler')
        node.write_text('pinned node')
        context = {'directory': directory, 'workspace': workspace, 'compiler': compiler,
                   'journal': directory / 'admissions.jsonl', 'env': {},
                   'policy': {'seedSha256': gate.bootstrap.digest(compiler)}}
        context['journal'].write_text('')
        driver = workspace / 'packages/Flat-Compiler/dist/es6/production-driver.js'
        calls = []
        def execute(argv, cwd, env, log, journal, **kwargs):
            calls.append(argv)
            log.write_text('actual producer record parsing covered independently')
            if argv[1] == str(compiler):
                driver.parent.mkdir(parents=True, exist_ok=True)
                driver.write_text('built by pinned compiler')
                return 0
            self.assertEqual(argv[1], str(driver))
            scenario, capacity = argv[2:4]
            destination = Path(argv[argv.index('-d') + 1]) / argv[argv.index('-o') + 1]
            code = 1 if scenario.startswith('cancel-') else 0
            kwargs['cleanup_observation'].update(pid=42, exit_code=code,
                wait_completed=True, child_reaped=True, process_group_absent=True)
            if not code:
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_text('same compiled production output')
            if code:
                raise gate.bootstrap.CommandFailure(argv, code, log)
            return 0
        def report(log, arguments, scenario, capacity, tool, destination):
            self.assertEqual(tool, gate.bootstrap.digest(driver))
            return {'scenario': scenario, 'capacity': capacity}
        with mock.patch.object(gate, 'execute_production') as prepare, \
             mock.patch.object(gate, 'observed_compiler_arguments', return_value=['src', '-target', 'es6']), \
             mock.patch.object(gate.bootstrap, 'run_command', side_effect=execute), \
             mock.patch.object(gate, 'production_read_records', side_effect=report), \
             mock.patch.object(gate, 'manifest_lifecycle', return_value=[]), \
             mock.patch.object(gate, 'artifact_lifecycle', return_value=True), \
             mock.patch.object(gate, 'process_receipt_references', return_value={}), \
             mock.patch.object(gate, 'driver_source_inputs', return_value={}):
            result = gate.run_production_driver(context, {'node': (node, gate.bootstrap.digest(node))}, None, 20)
        self.assertEqual([call.args[1] for call in prepare.call_args_list], ['Flat-Compiler', 'Flat-Core'])
        self.assertEqual(len(calls), 9)
        self.assertEqual(calls[0][:2], [str(node), str(compiler)])
        self.assertIn('flat/compiler/CompilerProductionDriver', calls[0])
        self.assertEqual({(run['scenario'], run['capacity']) for run in result['runs']},
            {(scenario, capacity) for scenario in gate.DRIVER_SCENARIOS
             for capacity in (1, 3)})
        self.assertEqual(result['driver']['sha256'], gate.bootstrap.digest(driver))

    def test_driver_records_require_actual_work_and_cancellation_readiness(self):
        for scenario in ('forward', 'reverse', 'cancel-after-read', 'cancel-after-stage'):
            log, argv, destination, events, report, batch, write = self.driver_log(scenario)
            self.assertEqual(gate.production_read_records(log, argv, scenario, 1, 'a' * 64, destination), report)
            if scenario.startswith('cancel-'):
                events[2]['transition'] = 'consumed'
                write()
                with self.assertRaises(ValueError):
                    gate.production_read_records(log, argv, scenario, 1, 'a' * 64, destination)

    def test_parallel_cancellation_requires_observed_overlap(self):
        for scenario in ('cancel-after-read-forward', 'cancel-after-stage-reverse'):
            log, argv, destination, *_ = self.driver_log(scenario, 3)
            with self.subTest(scenario=scenario), self.assertRaisesRegex(ValueError, 'selected capacity'):
                gate.production_read_records(log, argv, scenario, 3, 'a' * 64, destination)

    def test_rehashed_driver_trace_requires_real_read_ownership(self):
        for scenario in ('forward', 'cancel-after-read-forward', 'cancel-after-stage-reverse'):
            log, argv, destination, events, report, batch, write = self.driver_log(scenario)
            if scenario == 'forward':
                events.pop()  # falsely report zero retained without consumption
            elif scenario.startswith('cancel-after-read'):
                events[2]['source'] = 'never-started.flat'
            else:
                readiness = events.pop()
                readiness.update(active=1, retained=1, settled=0)
                events.insert(2, readiness)
            digest = gate.hashlib.sha256()
            for index, event in enumerate(events, 1):
                event['sequence'] = index
                digest.update(json.dumps([event['transition'], event['source']], separators=(',', ':')).encode() + b'\n')
            report['eventDigest'] = 'sha256:' + digest.hexdigest()
            write()
            with self.subTest(scenario=scenario), self.assertRaises(ValueError):
                gate.production_read_records(log, argv, scenario, 1, 'a' * 64, destination)

    def test_driver_schedule_equivalence_compares_outputs_and_diagnostics(self):
        source = self.root / 'driver-source.flat'
        source.write_text('real source stand-in for receipt-only test')
        compiler = self.root / 'builder.js'
        compiler.write_text('pinned builder')
        driver = self.root / 'driver.js'
        driver.write_text('pinned built driver')
        build_log = self.root / 'driver-build.log'
        build_log.write_text('compiler completed')
        reference = lambda path: {'path': path.relative_to(self.root).as_posix(), 'sha256': gate.bootstrap.digest(path)}
        sources = {'packages/Flat-Core/src/Input.flat': gate.bootstrap.digest(source)}
        destination = self.root / 'workspace/packages/Flat-Core/dist/production-driver/forward-1/test.js'
        artifact = self.root / 'driver-output.js'
        artifact.write_text('same generated artifact')
        report = {'admitted': 1, 'exitCode': 0}
        value = {'source_manifest_sha256': gate.fingerprint(sources), 'build_source_manifest': sources,
                 'compiler_sha256': gate.bootstrap.digest(compiler), 'compiler': reference(compiler),
                 'driver': reference(driver), 'build_log': reference(build_log), 'runs': []}
        for scenario in gate.DRIVER_SCENARIOS:
            for capacity in (1, 3):
                log = self.root / f'equivalence-{scenario}-{capacity}.log'
                log.write_text(json.dumps({'schema': 'flat.compiler.diagnostics.v1', 'records': []}) + '\n')
                value['runs'].append({'scenario': scenario, 'capacity': capacity, 'arguments': [],
                    'destination': str(destination), 'log': reference(log), 'report': dict(report),
                    'inputs': {name: {'sha256': sha, 'reference': reference(source)} for name, sha in sources.items()},
                    'process_cleanup': {'pid': 42, 'exit_code': 0, 'wait_completed': True,
                                        'child_reaped': True, 'process_group_absent': True},
                    'temporary_outputs_after': [], 'artifact_lifecycle': [], 'manifest_lifecycle': [],
                    'artifacts': {'test.js': reference(artifact)} if not scenario.startswith('cancel-') else {}})
        with mock.patch.object(gate, 'production_read_records', return_value=report), \
             mock.patch.object(gate, 'validate_process_receipts', side_effect=lambda root, run, code: run['process_cleanup']), \
             mock.patch.object(gate, 'validate_driver_inputs'), \
             mock.patch.object(gate, 'manifest_lifecycle', return_value=[]), \
             mock.patch.object(gate, 'artifact_lifecycle', return_value=True):
            self.assertTrue(gate.validate_driver_evidence(self.root, value, gate.fingerprint(sources),
                                                        gate.bootstrap.digest(compiler)))
            # Equal output on a different admitted source is not determinism.
            alternate = 'packages/Flat-Core/src/Other.flat'
            sources[alternate] = gate.bootstrap.digest(source)
            value['source_manifest_sha256'] = gate.fingerprint(sources)
            run = value['runs'][1]
            original = run['inputs']
            run['inputs'] = {alternate: next(iter(original.values()))}
            with self.assertRaisesRegex(ValueError, 'schedule-dependent inputs'):
                gate.validate_driver_evidence(self.root, value, gate.fingerprint(sources), gate.bootstrap.digest(compiler))
            run['inputs'] = original
            other = self.root / 'schedule-dependent.js'
            other.write_text('different generated artifact')
            value['runs'][1]['artifacts']['test.js'] = reference(other)
            with self.assertRaisesRegex(ValueError, 'schedule-dependent artifact'):
                gate.validate_driver_evidence(self.root, value, gate.fingerprint(sources), gate.bootstrap.digest(compiler))
            value['runs'][1]['artifacts']['test.js'] = reference(artifact)
            log = self.root / value['runs'][1]['log']['path']
            log.write_text(json.dumps({'schema': 'flat.compiler.diagnostics.v1', 'records': [
                {'code': 'different', 'message': 'semantic diagnostic', 'source': 'src/Input.flat', 'range': None}]}) + '\n')
            value['runs'][1]['log'] = reference(log)
            with self.assertRaisesRegex(ValueError, 'schedule-dependent diagnostics'):
                gate.validate_driver_evidence(self.root, value, gate.fingerprint(sources), gate.bootstrap.digest(compiler))

    def test_reverse_driver_validates_settlement_not_digest_equality(self):
        log, argv, destination, events, report, batch, write = self.driver_log('reverse', 2)
        revision = report['revision']
        events.clear()
        def event(source, transition, admitted, settled, active, retained):
            events.append({'schema': 'flat.compiler.source-read-event.v1', 'sequence': len(events) + 1,
                'revision': revision, 'destination': str(destination), 'capacity': 2,
                'source': source, 'transition': transition, 'admitted': admitted,
                'settled': settled, 'active': active, 'retained': retained})
        event('A.flat', 'admitted', 1, 0, 0, 1)
        event('A.flat', 'started', 1, 0, 1, 1)
        event('B.flat', 'admitted', 2, 0, 1, 2)
        event('B.flat', 'started', 2, 0, 2, 2)
        event('B.flat', 'settled', 2, 1, 1, 2)
        event('A.flat', 'settled', 2, 2, 0, 2)
        event('A.flat', 'consumed', 2, 2, 0, 1)
        event('B.flat', 'consumed', 2, 2, 0, 0)
        report.update(admitted=2, settled=2, peakActive=2, peakRetained=2)
        def digest():
            value = gate.hashlib.sha256()
            for item in events:
                value.update(json.dumps([item['transition'], item['source']], separators=(',', ':')).encode() + b'\n')
            report['eventDigest'] = 'sha256:' + value.hexdigest()
        digest()
        write()
        self.assertEqual(gate.production_read_records(log, argv, 'reverse', 2, 'a' * 64, destination), report)
        # Recompute an internally consistent digest for a falsely labelled order:
        # digest integrity alone must not establish reverse scheduling.
        events[4]['source'], events[5]['source'] = 'A.flat', 'B.flat'
        digest()
        write()
        with self.assertRaisesRegex(ValueError, 'settlement order'):
            gate.production_read_records(log, argv, 'reverse', 2, 'a' * 64, destination)

    def test_driver_rejects_stale_tampered_warm_and_incomplete_records(self):
        for field, value in (('revision', 'sha256:' + 'c' * 64), ('eventDigest', 'sha256:' + '0' * 64),
                             ('optionsFingerprint', 'sha256:' + '0' * 64), ('admitted', 2),
                             ('activeAfter', 1), ('peakActive', 2), ('exitCode', 1)):
            log, argv, destination, events, report, batch, write = self.driver_log()
            report[field] = value
            write()
            with self.subTest(field=field), self.assertRaises(ValueError):
                gate.production_read_records(log, argv, 'forward', 1, 'a' * 64, destination)
        log, argv, destination, events, report, batch, write = self.driver_log()
        report['input']['reused'] = True
        write()
        with self.assertRaisesRegex(ValueError, 'warm'):
            gate.production_read_records(log, argv, 'forward', 1, 'a' * 64, destination)
        report['input']['reused'] = False
        batch['complete'] = False
        write()
        with self.assertRaisesRegex(ValueError, 'Incomplete production schedule diagnostics'):
            gate.production_read_records(log, argv, 'forward', 1, 'a' * 64, destination)
        log.write_text(json.dumps(report) + '\n')
        with self.assertRaisesRegex(ValueError, 'Missing production source-read events'):
            gate.production_read_records(log, argv, 'forward', 1, 'a' * 64, destination)

    def test_driver_argument_selection_preserves_admitted_dependencies(self):
        args = ['src', '-l', '/known/library', '-library', '-threads', '8', '-main', 'Old',
                '-d', 'dist', '-o', 'test.js', '-target', 'es6']
        self.assertEqual(gate.driver_arguments(args, Path('/output/driver.js'), 'flat/compiler/CompilerProductionDriver'),
            ['src', '-l', '/known/library', '-target', 'es6', '-x', '**/*_Test*.flat',
             '-main', 'flat/compiler/CompilerProductionDriver',
             '-d', '/output', '-o', 'driver.js'])

    def test_predeclared_scaling_plan_and_rss_units(self):
        path = self.root / 'scaling-plan.json'
        source_sha = 'a' * 64
        plan = {'schema': 'flat.dogfood.scaling-plan.v1', 'source_manifest_sha256': source_sha,
            'tiers': [{'package': package, 'min_source_bytes': 100 * 2 ** index,
                       'min_sources': 1, 'max_rss_bytes': 100000000,
                       'max_retained_sources': 3, 'max_retained_source_bytes': 1000000}
                      for index, package in enumerate(('Flat-Core', 'Flat-Parser', 'Flat-Compiler'))],
            'max_rss_growth_numerator': 2, 'max_rss_growth_denominator': 1,
            'min_input_growth_factor': 2,
            'timer': {'kind': 'bsd-time', 'path': '/usr/bin/time', 'sha256': 'b' * 64}}
        self.write(path, plan)
        self.assertEqual(gate.scaling_plan(path, gate.bootstrap.digest(path), source_sha), plan)
        with self.assertRaisesRegex(ValueError, 'digest mismatch'):
            gate.scaling_plan(path, '0' * 64, source_sha)
        with self.assertRaisesRegex(ValueError, 'Stale'):
            gate.scaling_plan(path, gate.bootstrap.digest(path), 'c' * 64)
        for field in ('max_rss_growth_numerator', 'min_input_growth_factor'):
            changed = copy.deepcopy(plan)
            changed[field] = 0
            self.write(path, changed)
            with self.assertRaises(ValueError):
                gate.scaling_plan(path, gate.bootstrap.digest(path), source_sha)
        rss = self.root / 'rss.txt'
        rss.write_text('  123456 maximum resident set size\n')
        self.assertEqual(gate.rss_bytes(rss, 'bsd-time'), 123456)
        rss.write_text('flat-maxrss-kib=123\n')
        self.assertEqual(gate.rss_bytes(rss, 'gnu-time'), 123 * 1024)
        rss.write_text('flat-maxrss-kib=123\nflat-maxrss-kib=124\n')
        with self.assertRaisesRegex(ValueError, 'ambiguous'):
            gate.rss_bytes(rss, 'gnu-time')
        verdict = gate.production_gates({})
        self.assertFalse(verdict['gates']['production-measured-memory-scaling'])
        self.assertFalse(verdict['full_acceptance'])

    def test_scaling_enforces_predeclared_size_rss_and_growth_budgets(self):
        plan_path = self.root / 'budget-plan.json'
        packages = ('Flat-Core', 'Flat-Parser', 'Flat-Compiler')
        source_sha = 'a' * 64
        plan = {'schema': 'flat.dogfood.scaling-plan.v1', 'source_manifest_sha256': source_sha,
            'tiers': [{'package': package, 'min_source_bytes': 10 * 2 ** index,
                       'min_sources': 1, 'max_rss_bytes': 1000,
                       'max_retained_sources': 3, 'max_retained_source_bytes': 1000000} for index, package in enumerate(packages)],
            'max_rss_growth_numerator': 2, 'max_rss_growth_denominator': 1,
            'min_input_growth_factor': 2,
            'timer': {'kind': 'gnu-time', 'path': '/usr/bin/time', 'sha256': 'b' * 64}}
        # GNU measurements are KiB, so declare budgets before validating them.
        for tier in plan['tiers']:
            tier['max_rss_bytes'] = 100000
        self.write(plan_path, plan)
        reference = lambda path: {'path': path.relative_to(self.root).as_posix(), 'sha256': gate.bootstrap.digest(path)}
        timer = self.root / 'timer.bin'
        timer.write_bytes(b'reviewed test timer')
        plan['timer']['sha256'] = gate.bootstrap.digest(timer)
        self.write(plan_path, plan)
        value = {'plan': reference(plan_path), 'timer': reference(timer), 'tiers': []}
        baseline = {}
        for index, package in enumerate(packages):
            source = self.root / f'source-{index}.flat'
            source.write_text('x' * (10 * 2 ** index))
            identity = f'packages/{package}/src/Input.flat'
            baseline[identity] = gate.bootstrap.digest(source)
            rss = self.root / f'peak-{index}.rss'
            rss.write_text('flat-maxrss-kib=10\n')
            log = self.root / f'scale-{index}.log'
            log.write_text(json.dumps({'schema': 'flat.compiler.diagnostics.v1', 'complete': True, 'records': []}) + '\n')
            workspace = self.root / f'workspace-{index}'
            artifact = workspace / 'packages' / package / 'dist' / 'scaling' / 'test.js'
            artifact.parent.mkdir(parents=True)
            artifact.write_text('generated code')
            ordinary = {'package': package, 'workspace': workspace.relative_to(self.root).as_posix(),
                'commands': [{'compiler_argv': ['/node', '/compiler.js', 'src']}],
                'artifacts': {'test.js': gate.bootstrap.digest(artifact)}}
            source = workspace / identity
            source.parent.mkdir(parents=True, exist_ok=True)
            source.write_text('x' * (10 * 2 ** index))
            events = []
            for sequence, (transition, retained) in enumerate((('admitted', 1), ('started', 1), ('settled', 1), ('consumed', 0)), 1):
                events.append({'schema': 'flat.compiler.source-read-event.v1', 'source': str(source),
                               'sequence': sequence, 'transition': transition, 'retained': retained})
            log.write_text(''.join(json.dumps(event) + '\n' for event in events)
                           + json.dumps({'schema': 'flat.compiler.diagnostics.v1', 'complete': True, 'records': []}) + '\n')
            value['tiers'].append({'package': package, 'log': reference(log), 'rss': reference(rss),
                'ordinary': ordinary,
                'artifact': reference(artifact), 'arguments': gate.driver_arguments(['src'], artifact), 'destination': str(artifact),
                'report': {'admitted': 1, 'capacity': 3, 'peakRetained': 1, 'retainedAfter': 0}, 'rss_bytes': 10240,
                'retention': {'scope': 'accepted-driver-source-read-window', 'peak_sources': 1,
                              'peak_source_bytes': source.stat().st_size, 'sources_after': 0, 'source_bytes_after': 0},
                'inputs': {identity: {'sha256': baseline[identity], 'bytes': source.stat().st_size,
                                     'reference': reference(source)}}})
        with mock.patch.object(gate, 'production_read_records', return_value={
                 'admitted': 1, 'capacity': 3, 'peakRetained': 1, 'retainedAfter': 0}), \
             mock.patch.object(gate, 'validate_scaling_command'), \
             mock.patch.object(gate, 'validate_production_run', return_value=baseline), \
             mock.patch.object(gate, 'semantic_diagnostics', return_value={'complete': True, 'records': []}):
            self.assertTrue(gate.validate_scaling(self.root, value, source_sha, baseline, 'c' * 64))
            # Even identical bytes in another valid hash-bound file do not
            # identify the selected compiler destination.
            tier = value['tiers'][0]
            original_reference = tier['artifact']
            arbitrary = self.root / 'arbitrary.js'
            arbitrary.write_text('generated code')
            tier['artifact'] = reference(arbitrary)
            with self.assertRaisesRegex(ValueError, 'does not identify tier destination'):
                gate.validate_scaling(self.root, value, source_sha, baseline, 'c' * 64)
            tier['artifact'] = original_reference
            log = self.root / tier['log']['path']
            original_log = log.read_text()
            log.write_text(json.dumps({'schema': 'flat.compiler.diagnostics.v1', 'complete': True,
                'records': [{'code': 'wrong', 'message': 'different semantic result',
                             'source': 'src/Input.flat', 'range': None}]}) + '\n')
            tier['log'] = reference(log)
            with self.assertRaisesRegex(ValueError, 'diagnostics differ from ordinary'):
                gate.validate_scaling(self.root, value, source_sha, baseline, 'c' * 64)
            log.write_text(json.dumps({'schema': 'flat.compiler.diagnostics.v1', 'complete': False, 'records': []}) + '\n')
            tier['log'] = reference(log)
            with self.assertRaisesRegex(ValueError, 'Incomplete scaling/baseline diagnostics'):
                gate.validate_scaling(self.root, value, source_sha, baseline, 'c' * 64)
            log.write_text(original_log)
            tier['log'] = reference(log)
            ordinary_digest = tier['ordinary']['artifacts']['test.js']
            tier['ordinary']['artifacts']['test.js'] = '0' * 64
            with self.assertRaisesRegex(ValueError, 'artifact bytes differ from ordinary'):
                gate.validate_scaling(self.root, value, source_sha, baseline, 'c' * 64)
            tier['ordinary']['artifacts']['test.js'] = ordinary_digest
            value['tiers'][1]['rss_bytes'] = 1
            with self.assertRaisesRegex(ValueError, 'RSS budget'):
                gate.validate_scaling(self.root, value, source_sha, baseline, 'c' * 64)
            value['tiers'][1]['rss_bytes'] = 10240
            plan['tiers'][-1]['min_source_bytes'] = 41
            self.write(plan_path, plan)
            value['plan'] = reference(plan_path)
            with self.assertRaisesRegex(ValueError, 'below predeclared'):
                gate.validate_scaling(self.root, value, source_sha, baseline, 'c' * 64)
            plan['tiers'][-1]['min_source_bytes'] = 40
            plan['max_rss_growth_numerator'] = 1
            plan['max_rss_growth_denominator'] = 2
            self.write(plan_path, plan)
            value['plan'] = reference(plan_path)
            with self.assertRaisesRegex(ValueError, 'memory growth'):
                gate.validate_scaling(self.root, value, source_sha, baseline, 'c' * 64)

    def test_ordinary_products_and_invalid_controls_are_mandatory(self):
        verdict = gate.production_gates({})
        self.assertFalse(verdict['gates']['ordinary-production-products'])
        self.assertFalse(verdict['gates']['invalid-production-controls'])

    def test_invalid_control_requires_complete_nonempty_diagnostics(self):
        batch = {'schema': 'flat.compiler.diagnostics.v1', 'revision': 'sha256:' + 'a' * 64,
                 'complete': True, 'records': [{'code': 'syntax.invalid', 'message': 'invalid input',
                                             'source': 'src/Input.flat', 'range': None}]}
        log = self.root / 'invalid.log'
        log.write_text(json.dumps(batch) + '\n')
        with self.assertRaisesRegex(ValueError, 'Missing actual invalid invocation admission'):
            gate.invalid_diagnostics(log, self.root)
        for change in ({'complete': False}, {'records': []}, {'revision': ''}):
            invalid = dict(batch, **change)
            log.write_text(json.dumps(invalid) + '\n')
            with self.subTest(change=change), self.assertRaises(ValueError):
                gate.invalid_diagnostics(log, self.root)

    def test_ordinary_products_execute_fresh_products_and_retain_invalid_controls(self):
        directory = self.root / 'ordinary'
        workspace = directory / 'workspace'
        (directory / 'logs').mkdir(parents=True)
        for package in ('Flat-Core', 'Airship', 'Flat-Compiler'):
            (workspace / 'packages' / package / 'src').mkdir(parents=True)
        mutation = 'packages/Flat-Core/src/Input.flat'
        (workspace / mutation).write_text('class Input {}\n')
        compiler = directory / 'stage2-compiler.js'
        runner = directory / 'stage2-airship.js'
        for path in (compiler, runner):
            path.write_text('stage2 ' + path.name)
        context = {'workspace': workspace, 'directory': directory, 'compiler': compiler, 'runner': runner,
            'policy': {}, 'journal': directory / 'journal.jsonl'}
        node = directory / 'node'
        node.write_text('reviewed Node')
        node_seed = {'path': str(node), 'sha256': gate.bootstrap.digest(node)}
        seeds = {'node': (node, node_seed['sha256'])}
        for package in ('Airship', 'Flat-Compiler'):
            self.write(workspace / 'packages' / package / 'flat.json', {'sources': {'main': {}, 'flatc': {}}})
        tools = {gate.bootstrap.PRODUCTS[0]: gate.bootstrap.digest(compiler),
                 gate.bootstrap.PRODUCTS[1]: gate.bootstrap.digest(runner)}
        fresh_compiler = workspace / gate.bootstrap.PRODUCTS[0]
        fresh_airship = workspace / gate.bootstrap.PRODUCTS[1]
        core_test = workspace / 'packages/Flat-Core/dist/es6/test.js'
        calls = []
        def reference(path):
            return {'path': path.relative_to(self.root).as_posix(), 'sha256': gate.bootstrap.digest(path)}
        def execute(ctx, argv, cwd, seeds, budget, seconds, expected_exit=0):
            calls.append(argv)
            journal = directory / f'journal-{len(calls)}.jsonl'
            log = directory / f'command-{len(calls)}.log'
            entries = []
            if argv[1] == str(runner):
                package = Path(argv[argv.index('-f') + 1]).name
                destination = fresh_airship if package == 'Airship' else fresh_compiler
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_text('fresh ordinary ' + package)
                entries = [{'decision': 'allow', 'command': '/pinned/node', 'args': [str(compiler), 'src']}]
            elif argv[1] == str(fresh_airship):
                if 'install' in argv:
                    core_test.parent.mkdir(parents=True, exist_ok=True)
                    core_test.write_text('ordinary Core runtime')
                    entries = [{'decision': 'allow', 'command': '/pinned/node',
                        'args': [str(fresh_compiler), 'src', '-d', str(core_test.parent), '-o', 'test.js']}]
                else:
                    entries = [{'decision': 'allow', 'command': '/pinned/node', 'args': [str(core_test)]}]
            else:
                self.assertEqual(argv[1], str(fresh_compiler))
                self.assertEqual(expected_exit, 1)
                self.assertNotEqual((workspace / mutation).read_text(), 'class Input {}\n')
            journal.write_text(''.join(json.dumps(entry) + '\n' for entry in entries))
            log.write_text(json.dumps({'schema': 'flat.compiler.diagnostics.v1', 'revision': 'sha256:' + 'b' * 64,
                'complete': True, 'records': [{'code': 'invalid', 'message': 'invalid input',
                    'source': mutation, 'range': None}] if expected_exit else []}) + '\n')
            return {'argv': argv, 'cwd': str(cwd), 'exit_status': expected_exit,
                'log': reference(log), 'journal': reference(journal), 'admission_offset': 0,
                'tool': reference(Path(argv[1])), 'node_sha256': node_seed['sha256'],
                'process_cleanup': {'pid': 42, 'exit_code': expected_exit, 'wait_completed': True,
                                    'child_reaped': True, 'process_group_absent': True}, 'temporary_outputs_after': []}
        baseline = gate.scenario_sources(None, workspace)
        # Orchestration-only seams; admission/hash rejection is exercised below.
        closure = {str(workspace / mutation): baseline[mutation]}
        def parsed(log, workspace, bindings):
            self.assertEqual(bindings['sources'][str(workspace / mutation)],
                             gate.bootstrap.digest(Path(bindings['retained_sources'][str(workspace / mutation)])))
            return gate.schema_log_records(log, 'flat.compiler.diagnostics.v1')
        with mock.patch.object(gate, 'product_command', side_effect=execute), \
             mock.patch.object(gate, 'ordinary_source_closure', return_value=closure), \
             mock.patch.object(gate, 'observe_node_version', return_value={'version': '24.18.0'}), \
             mock.patch.object(gate, 'invalid_diagnostics', side_effect=parsed):
            result = gate.run_ordinary_products(context, seeds, None, 20, mutation)
        self.assertEqual(len(calls), 6)
        self.assertEqual(calls[0][calls[0].index('install') + 1], '-t')
        self.assertEqual(calls[1][calls[1].index('install') + 1], 'flatc')
        self.assertEqual(gate.scenario_sources(None, workspace), baseline)
        probe = directory / 'node-version.cjs'
        probe.write_text(gate.NODE_VERSION_PROBE)
        result['node_runtime']['command'] = dict(result['core_run'], tool=reference(probe),
                                               argv=[str(node), str(probe)])
        with mock.patch.object(gate, 'ordinary_source_closure', return_value=closure), \
             mock.patch.object(gate, 'measured_node_version', return_value='24.18.0'), \
             mock.patch.object(gate, 'persistent_records', return_value=[{'inputFingerprint': 'sha256:' + 'b' * 64}]), \
             mock.patch.object(gate, 'invalid_diagnostics', side_effect=parsed):
            self.assertTrue(gate.validate_ordinary_products(self.root, result, baseline, tools, node_seed))
            result['controls']['syntax']['diagnostics'][0]['complete'] = False
            with self.assertRaisesRegex(ValueError, 'Changed invalid-control'):
                gate.validate_ordinary_products(self.root, result, baseline, tools, node_seed)
            result['controls']['syntax']['diagnostics'][0]['complete'] = True
            saved_command = result['controls']['name']['command']['argv']
            result['controls']['name']['command']['argv'] = saved_command + ['--java-fallback']
            with self.assertRaisesRegex(ValueError, 'arguments mismatch'):
                gate.validate_ordinary_products(self.root, result, baseline, tools, node_seed)
            result['controls']['name']['command']['argv'] = saved_command
            result['products']['Flat-Compiler']['build']['tool']['sha256'] = '0' * 64
            with self.assertRaises(ValueError):
                gate.validate_ordinary_products(self.root, result, baseline, tools, node_seed)

        def unexpected(ctx, argv, cwd, seeds, budget, seconds, expected_exit=0):
            command = execute(ctx, argv, cwd, seeds, budget, seconds, expected_exit)
            if expected_exit:
                destination = Path(argv[argv.index('-d') + 1]) / argv[argv.index('-o') + 1]
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_text('unexpected executable')
                command['exit_status'] = 0
            return command
        # A separate fresh workspace would normally be used. Clear only the
        # stand-in artifacts owned by this unit test before replaying builds.
        fresh_airship.unlink()
        fresh_compiler.unlink()
        with mock.patch.object(gate, 'product_command', side_effect=unexpected), \
             mock.patch.object(gate, 'ordinary_source_closure', return_value=closure), \
             mock.patch.object(gate, 'observe_node_version', return_value={'version': '24.18.0'}):
            with self.assertRaisesRegex(ValueError, 'unexpectedly succeeded'):
                gate.run_ordinary_products(context, seeds, None, 20, mutation)
        retained = gate.read_json(directory / 'ordinary-products.json')['controls']['syntax']
        self.assertEqual(retained['command']['exit_status'], 0)
        self.assertTrue(retained['output_exists'])
        self.assertIsNotNone(retained['output'])
        self.assertEqual((self.root / retained['source']['path']).read_bytes(),
                         b'class Input {}\n' + gate.INVALID_CONTROLS['syntax'].encode())
        self.assertEqual((workspace / mutation).read_text(), 'class Input {}\n')

    def test_ordinary_airship_overlay_matches_canonical_stage_product(self):
        repo = Path(__file__).resolve().parents[3]
        package = repo / 'packages/Airship'
        base = json.loads((package / 'flat.json').read_text())
        overlay = json.loads((package / 'flat.js.json').read_text())
        # Airship selects js overrides for es6 and merges scalar source fields.
        main = dict(base['sources']['main'], **overlay['sources']['main'])
        path = f"packages/Airship/{main['outDirectory']}/{main['outFile']}"
        self.assertEqual(path, 'packages/Airship/dist/airship.js')
        self.assertEqual(path, gate.bootstrap.PRODUCTS[1])
        self.assertEqual(overlay['sources']['test']['outFile'], 'test.js')

    def test_invalid_diagnostics_reject_stale_captured_invocation(self):
        log = self.root / 'invalid-admission.log'
        batch = {'schema': 'flat.compiler.diagnostics.v1', 'revision': 'sha256:' + 'a' * 64,
                 'complete': True, 'records': [{'code': 'invalid', 'message': 'invalid',
                                              'source': 'src/Input.flat', 'range': None}]}
        log.write_text(json.dumps(batch) + '\n')
        with self.assertRaisesRegex(ValueError, 'Missing actual invalid invocation admission'):
            gate.invalid_diagnostics(log, self.root)

    def test_product_command_retains_unexpected_exit_before_rejection(self):
        directory = self.root / 'unexpected'
        (directory / 'logs').mkdir(parents=True)
        workspace = directory / 'workspace'
        (workspace / 'packages').mkdir(parents=True)
        node, tool = directory / 'node', directory / 'compiler.js'
        node.write_text('pinned node')
        tool.write_text('pinned compiler')
        context = {'directory': directory, 'workspace': workspace, 'env': {}, 'journal': directory / 'journal'}
        def execute(argv, cwd, env, log, journal, **kwargs):
            log.write_text('unexpected successful compile')
            kwargs['cleanup_observation'].update(pid=42, exit_code=0, wait_completed=True,
                                                 child_reaped=True, process_group_absent=True)
        with mock.patch.object(gate.bootstrap, 'run_command', side_effect=execute):
            command = gate.product_command(context, [str(node), str(tool)], workspace,
                {'node': (node, gate.bootstrap.digest(node))}, None, 20, expected_exit=1)
        self.assertEqual(command['exit_status'], 0)
        self.assertEqual(gate.read_json(directory / 'product-commands.json')[0], command)

    def test_product_validator_binds_reviewed_node_path_and_hash(self):
        node = self.root / 'node'
        tool = self.root / 'executed.js'
        node.write_text('reviewed node')
        tool.write_text('executed')
        log = self.root / 'executed.log'
        log.write_text('executed')
        journal = self.root / 'executed.journal'
        journal.write_text('')
        ref = lambda path: {'path': path.name, 'sha256': gate.bootstrap.digest(path)}
        command = {'argv': [str(node), str(tool)], 'tool': ref(tool), 'log': ref(log), 'journal': ref(journal),
            'admission_offset': 0, 'exit_status': 0, 'node_sha256': gate.bootstrap.digest(node),
            'process_cleanup': {'pid': 42, 'exit_code': 0, 'wait_completed': True, 'child_reaped': True,
                                'process_group_absent': True}, 'temporary_outputs_after': []}
        seed = {'path': str(node), 'sha256': gate.bootstrap.digest(node)}
        self.assertEqual(gate.validate_product_command(self.root, command, 0, seed), [])
        command['node_sha256'] = '0' * 64
        with self.assertRaisesRegex(ValueError, 'reviewed Node'):
            gate.validate_product_command(self.root, command, 0, seed)
        command['node_sha256'] = seed['sha256']
        command['argv'][0] = '/unreviewed/node'
        with self.assertRaisesRegex(ValueError, 'reviewed Node'):
            gate.validate_product_command(self.root, command, 0, seed)

    def admission_fixture(self):
        workspace = self.root / 'admitted-workspace'
        workspace.mkdir()
        source = workspace / 'Input.flat'
        source.write_text('invalid production bytes')
        options = ['Input.flat', '-o', 'output.js']
        tool = 'a' * 64
        entries = [{'identity': str(source), 'digest': gate.bootstrap.digest(source)}]
        digest = lambda value: gate.hashlib.sha256(json.dumps(value, ensure_ascii=False,
            separators=(',', ':')).encode()).hexdigest()
        configuration = digest({'schema': 'flat.compiler.incremental.v1', 'publication': 'staged-sha256-v1',
            'options': options, 'tool': tool, 'node': '24.18.0', 'maxSourceBytes': 4194304,
            'maxOutputBytes': 67108864})
        revision = 'sha256:' + digest({'configuration': configuration, 'entries': entries})
        records = [{'schema': 'flat.compiler.invocation-source.v1', 'revision': revision, 'sequence': 1,
            'identity': str(source), 'contentFingerprint': 'sha256:' + entries[0]['digest']},
            {'schema': 'flat.compiler.invocation-admission.v1', 'revision': revision,
             'destination': str(workspace / 'output.js'), 'toolFingerprint': 'sha256:' + tool,
             'optionsFingerprint': 'sha256:' + digest(options), 'configurationFingerprint': 'sha256:' + configuration,
             'sourceInventoryFingerprint': 'sha256:' + digest(entries), 'sourceCount': 1},
            {'schema': 'flat.compiler.diagnostics.v1', 'revision': revision, 'complete': True,
             'records': [{'code': 'invalid', 'message': 'invalid source', 'source': str(source), 'range': None}]}]
        context = {'options': options, 'tool_sha256': tool, 'node_version': '24.18.0',
            'destination': str(workspace / 'output.js'), 'sources': {str(source): gate.bootstrap.digest(source)}}
        log = self.root / 'admitted.log'
        def write():
            log.write_text(''.join(json.dumps(value) + '\n' for value in records))
        write()
        return log, workspace, records, context, write

    def test_invalid_admission_binds_real_source_seal_options_and_diagnostic_revision(self):
        log, workspace, records, context, write = self.admission_fixture()
        batches = gate.invalid_diagnostics(log, workspace, context)
        self.assertEqual(batches[0]['records'][0]['source'], 'Input.flat')
        for index, field, bad in ((0, 'sequence', 2), (0, 'revision', 'sha256:' + 'b' * 64),
                (0, 'identity', '/foreign/Input.flat'), (0, 'contentFingerprint', 'sha256:' + 'b' * 64),
                (1, 'sourceCount', 2), (1, 'sourceInventoryFingerprint', 'sha256:' + 'b' * 64),
                (1, 'optionsFingerprint', 'sha256:' + 'b' * 64), (1, 'configurationFingerprint', 'sha256:' + 'b' * 64),
                (1, 'toolFingerprint', 'sha256:' + 'b' * 64), (1, 'destination', '/foreign/output.js'),
                (2, 'revision', 'sha256:' + 'b' * 64), (2, 'complete', False)):
            original = records[index][field]
            records[index][field] = bad
            write()
            with self.subTest(index=index, field=field), self.assertRaises(ValueError):
                gate.invalid_diagnostics(log, workspace, context)
            records[index][field] = original
        write()
        for changed in (records[1:], records[:1] + records[2:], records + [records[1]],
                        [records[1], records[0], records[2]], [records[0], records[0], records[1], records[2]],
                        [records[0], records[2], records[1]]):
            log.write_text(''.join(json.dumps(value) + '\n' for value in changed))
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                gate.invalid_diagnostics(log, workspace, context)
        write()
        (workspace / 'Input.flat').write_text('changed after admission')
        with self.assertRaises(ValueError):
            gate.invalid_diagnostics(log, workspace, context)

    def test_invocation_sources_use_js_utf16_order_and_reject_reordering(self):
        log, workspace, records, context, write = self.admission_fixture()
        # Python scalar ordering differs from JS UTF-16 ordering here.
        identities = [str(workspace / (name + '.flat')) for name in ('\U00010000', '\ue000')]
        for identity in identities:
            Path(identity).write_text(identity)
        context['sources'] = {identity: gate.bootstrap.digest(Path(identity)) for identity in identities}
        entries = [{'identity': identity, 'digest': context['sources'][identity]} for identity in identities]
        configuration = records[1]['configurationFingerprint'][7:]
        revision = 'sha256:' + gate.node_json_digest({'configuration': configuration, 'entries': entries})
        seal = dict(records[1], revision=revision, sourceCount=2,
                    sourceInventoryFingerprint='sha256:' + gate.node_json_digest(entries))
        batch = dict(records[2], revision=revision,
                     records=[dict(records[2]['records'][0], source=identities[0])])
        sources = [{'schema': 'flat.compiler.invocation-source.v1', 'revision': revision, 'sequence': index,
                    'identity': entry['identity'], 'contentFingerprint': 'sha256:' + entry['digest']}
                   for index, entry in enumerate(entries, 1)]
        records[:] = sources + [seal, batch]
        write()
        self.assertEqual(len(gate.invalid_diagnostics(log, workspace, context)), 1)
        # Re-numbering the reordered records must not hide the ordering defect.
        records[0], records[1] = dict(sources[1], sequence=1), dict(sources[0], sequence=2)
        write()
        with self.assertRaisesRegex(ValueError, 'Unordered/duplicate invocation source identity'):
            gate.invalid_diagnostics(log, workspace, context)

    def test_invalid_admission_binds_retained_invalid_bytes_after_source_restore(self):
        log, workspace, records, context, write = self.admission_fixture()
        source = workspace / 'Input.flat'
        retained = self.root / 'actual-invalid.flat'
        retained.write_bytes(source.read_bytes())
        context['retained_sources'] = {str(source): str(retained)}
        source.write_text('restored baseline')
        self.assertEqual(len(gate.invalid_diagnostics(log, workspace, context)), 1)
        for key, bad in (('options', ['foreign.flat']), ('tool_sha256', 'b' * 64),
                         ('node_version', '24.17.0'), ('destination', str(workspace / 'foreign.js'))):
            changed = dict(context, **{key: bad})
            with self.subTest(key=key), self.assertRaises(ValueError):
                gate.invalid_diagnostics(log, workspace, changed)
        records[2]['records'][0]['source'] = str(workspace / 'foreign.flat')
        write()
        with self.assertRaisesRegex(ValueError, 'outside actual invocation closure'):
            gate.invalid_diagnostics(log, workspace, context)
        records[2]['records'][0]['source'] = str(source)
        write()
        retained.write_text('tampered retained bytes')
        with self.assertRaisesRegex(ValueError, 'retained source bytes changed'):
            gate.invalid_diagnostics(log, workspace, context)

    def test_measured_node_version_requires_exact_probe_bytes_and_log(self):
        probe = self.root / 'probe.cjs'
        probe.write_text(gate.NODE_VERSION_PROBE)
        log = self.root / 'probe.log'
        log.write_text(json.dumps({'schema': 'flat.dogfood.node-version.v1', 'version': '24.18.0'}) + '\n')
        reference = lambda path: {'path': path.name, 'sha256': gate.bootstrap.digest(path)}
        command = {'tool': reference(probe), 'log': reference(log)}
        self.assertEqual(gate.measured_node_version(self.root, command), '24.18.0')
        log.write_text(log.read_text() * 2)
        command['log'] = reference(log)
        with self.assertRaisesRegex(ValueError, 'Missing Node version observation'):
            gate.measured_node_version(self.root, command)
        probe.write_text('console.log("24.18.0")')
        command['tool'] = reference(probe)
        with self.assertRaisesRegex(ValueError, 'Changed Node version probe'):
            gate.measured_node_version(self.root, command)

    def test_successful_core_closure_is_bound_to_pinned_workload(self):
        log, workspace, records, context, write = self.admission_fixture()
        baseline = {'Input.flat': context['sources'][str(workspace / 'Input.flat')]}
        self.assertEqual(gate.ordinary_source_closure(log, workspace, baseline), context['sources'])
        for index, field, bad in ((0, 'sequence', 2), (0, 'contentFingerprint', 'sha256:' + 'b' * 64),
                                  (1, 'sourceCount', 2), (1, 'sourceInventoryFingerprint', 'sha256:' + 'b' * 64)):
            original = records[index][field]
            records[index][field] = bad
            write()
            with self.subTest(field=field), self.assertRaises(ValueError):
                gate.ordinary_source_closure(log, workspace, baseline)
            records[index][field] = original

    def test_manifest_lifecycle_uses_manifest_binding_and_real_owned_events(self):
        log = self.root / 'manifest.log'
        output = self.root / 'production/output.js'
        destination = str(output) + '.flat-incremental.json'
        temporary = destination + '.tmp-observed'
        revision = 'sha256:' + 'a' * 64
        report = {'scenario': 'forward', 'revision': revision, 'destination': str(output),
                  'manifestDeliveryFailures': 0}
        records = []
        for transition, path in (('temporary-created', temporary),
                ('temporary-created', temporary + '/manifest'), ('published', None),
                ('temporary-removed', temporary + '/manifest'), ('temporary-removed', temporary),
                ('finalized', temporary)):
            records.append({'schema': 'flat.compiler.manifest-lifecycle.v1', 'sequence': len(records) + 1,
                'revision': revision, 'destination': destination, 'identity': 'output.js.flat-incremental.json',
                'transition': transition, 'path': path, 'failure': None,
                'removed': transition in ('temporary-removed', 'finalized')})
        def write():
            log.write_text(''.join(json.dumps(value) + '\n' for value in records))
        write()
        self.assertEqual(gate.manifest_lifecycle(log, report), records)
        for field, bad in (('revision', 'sha256:' + 'b' * 64), ('destination', str(output)),
                           ('sequence', 99), ('failure', 'failed finalizer'), ('removed', False)):
            original = records[-1][field]
            records[-1][field] = bad
            write()
            with self.subTest(field=field), self.assertRaises(ValueError):
                gate.manifest_lifecycle(log, report)
            records[-1][field] = original
        write()
        report['manifestDeliveryFailures'] = 1
        with self.assertRaisesRegex(ValueError, 'delivery incomplete'):
            gate.manifest_lifecycle(log, report)
        report['manifestDeliveryFailures'] = 0
        report['scenario'] = 'cancel-after-stage'
        with self.assertRaisesRegex(ValueError, 'published a manifest'):
            gate.manifest_lifecycle(log, report)
        log.write_text('')
        self.assertEqual(gate.manifest_lifecycle(log, report), [])
        report['scenario'] = 'forward'
        with self.assertRaisesRegex(ValueError, 'No actual temporary'):
            gate.manifest_lifecycle(log, report)

    def test_artifact_lifecycle_requires_owned_create_remove_and_finalization(self):
        path = self.root / 'artifact-lifecycle.log'
        destination = self.root / 'production/output.js'
        temporary = str(destination.parent / 'spool.flat-tmp-owned')
        report = {'revision': 'sha256:' + 'a' * 64, 'destination': str(destination),
                  'artifactDeliveryFailures': 0, 'scenario': 'cancel-after-stage-reverse'}
        records = []
        for transition in ('temporary-created', 'temporary-removed', 'finalized'):
            records.append({'schema': 'flat.compiler.artifact-lifecycle.v1',
                'revision': report['revision'], 'destination': report['destination'], 'identity': 'output.js',
                'sequence': len(records) + 1, 'transition': transition, 'path': temporary,
                'removed': transition != 'temporary-created', 'failure': None})
        def write():
            path.write_text(''.join(json.dumps(record) + '\n' for record in records))
        write()
        self.assertTrue(gate.artifact_lifecycle(path, report, True))
        for index in (1, 2):
            changed = copy.deepcopy(records)
            changed[index]['identity'] = 'unrelated.js'
            path.write_text(''.join(json.dumps(event) + '\n' for event in changed))
            with self.subTest(index=index), self.assertRaises(ValueError):
                gate.artifact_lifecycle(path, report, True)
        premature = [records[0], records[2], records[1]]
        path.write_text(''.join(json.dumps(dict(event, sequence=i)) + '\n'
                                for i, event in enumerate(premature, 1)))
        with self.assertRaises(ValueError):
            gate.artifact_lifecycle(path, report, True)
        published = dict(records[0], transition='published', path=None)
        for scenario, count in (('cancel-after-stage-reverse', 1), ('forward', 0), ('reverse', 2)):
            trace = records[:2] + [published] * count + records[2:]
            path.write_text(''.join(json.dumps(dict(event, sequence=i)) + '\n'
                                    for i, event in enumerate(trace, 1)))
            with self.subTest(scenario=scenario), self.assertRaisesRegex(ValueError, 'publication'):
                gate.artifact_lifecycle(path, dict(report, scenario=scenario), True)
        records[-1]['failure'] = 'cleanup failed'
        write()
        with self.assertRaisesRegex(ValueError, 'finalization failure'):
            gate.artifact_lifecycle(path, report, True)
        records[-1]['failure'] = None
        records.pop()
        write()
        with self.assertRaisesRegex(ValueError, 'Incomplete'):
            gate.artifact_lifecycle(path, report, True)
        path.write_text('')
        report['scenario'] = 'cancel-after-read-forward'
        self.assertTrue(gate.artifact_lifecycle(path, report, False))
        with self.assertRaisesRegex(ValueError, 'No actual temporary'):
            gate.artifact_lifecycle(path, report, True)

    def test_nullable_cleanup_wait_is_unmeasured_not_zero_or_pass(self):
        log = self.root / 'nullable-lifecycle.log'
        sample = self.lifecycle_sample('running-source-cancellation')
        sample.update(cancelled=True, cleanupWaitSamples=None)
        log.write_text(json.dumps(sample) + '\n')
        records = gate.lifecycle_records(log)
        self.assertIsNone(records[0]['cleanupWaitSamples'])
        verdict = gate.production_gates({'stage2_suites': {
            'Flat-Compiler': {'commands': [{'lifecycle': records}]}}})
        self.assertFalse(verdict['gates']['cancellation-waits-for-cleanup'])
        sample['cleanupWaitSamples'] = -1
        log.write_text(json.dumps(sample) + '\n')
        with self.assertRaisesRegex(ValueError, 'nullable lifecycle'):
            gate.lifecycle_records(log)

    def test_temporary_output_inventory_observes_without_deleting(self):
        workspace = self.root / 'temporary-workspace'
        dist = workspace / 'packages/P/dist'
        dist.mkdir(parents=True)
        (dist / 'test.js').write_text('production output')
        self.assertEqual(gate.temporary_output_inventory(workspace), [])
        lock = dist / 'test.js.flat-incremental.json.lock'
        lock.mkdir()
        staged = dist / 'spool.flat-tmp-owned'
        staged.mkdir()
        payload = staged / 'artifact-0.spool'
        payload.write_text('unfinished production payload')
        observed = gate.temporary_output_inventory(workspace)
        self.assertIn(lock.relative_to(workspace).as_posix(), observed)
        self.assertIn(payload.relative_to(workspace).as_posix(), observed)
        self.assertTrue(payload.exists())
        self.assertTrue(lock.exists())

    def test_process_cleanup_flags_are_not_promoted_to_cancellation_cleanup(self):
        commands = [{'process_cleanup': {'wait_completed': True, 'child_reaped': True,
                                        'process_group_absent': True}, 'temporary_outputs_after': []}]
        receipt = {'stage2_suites': {'Flat-Compiler': {'commands': commands}}}
        verdict = gate.production_gates(receipt)
        self.assertTrue(verdict['gates']['production-command-reaping'])
        self.assertTrue(verdict['gates']['production-terminal-staging-absent'])
        self.assertFalse(verdict['gates']['production-subprocess-filesystem-cleanup'])
        commands[0]['process_cleanup']['process_group_absent'] = False
        self.assertFalse(gate.production_gates(receipt)['gates']['production-command-reaping'])
        commands[0]['temporary_outputs_after'] = ['packages/P/dist/spool.flat-tmp-owned']
        self.assertFalse(gate.production_gates(receipt)['gates']['production-terminal-staging-absent'])

    def test_producer_records_reject_duplicate_and_truncated_json(self):
        log = self.root / 'lifecycle.log'
        log.write_text('{"schema":"flat.compiler.lifecycle.v1","scenario":"a","scenario":"b"}\n')
        with self.assertRaisesRegex(ValueError, 'Duplicate'):
            gate.lifecycle_records(log)
        log.write_text('{"schema":"flat.compiler.lifecycle.v1"\n')
        with self.assertRaisesRegex(ValueError, 'Malformed'):
            gate.lifecycle_records(log)

    def test_fucli_is_required_in_both_acceptance_inventories(self):
        expected = ('Airship', 'Flat-Project-Loading', 'Flat-Parser', 'Flat-Name-Binding',
                    'Flat-Bound-IR', 'Flat-ES6-Bound-Writer', 'Flat-Compiler', 'FuCli')
        self.assertEqual(gate.SUITES, expected)
        self.assertEqual(gate.bootstrap.REQUIRED_SUITES, expected)
        old = {name: {} for name in expected if name != 'FuCli'}
        verdict = gate.production_gates({'stage2_suites': old})
        self.assertFalse(verdict['gates']['required-production-suites'])
        self.assertIn('required-production-suites', verdict['blockers'])
        self.assertNotIn('seven-production-suites', verdict['gates'])
        self.assertFalse(verdict['full_acceptance'])

    def test_bootstrap_cannot_omit_fucli_or_accept_install_only(self):
        path = self.stages / 'stage2/manifest.json'
        original = gate.read_json(path)
        for operation in ('install', 'run'):
            changed = copy.deepcopy(original)
            for command in changed['commands']:
                if operation in command['argv'] and '/snapshot/packages/FuCli' in command['argv']:
                    command['argv'][3] = '/snapshot/packages/Flat-Core'
            self.write(path, changed)
            with self.subTest(operation=operation), self.assertRaisesRegex(ValueError, 'Missing bootstrap FuCli'):
                gate.validate_bootstrap(self.stages)
        self.write(path, original)

    def test_fucli_stage_commands_require_install_and_run_with_explicit_generated_compiler(self):
        for number in (1, 2):
            for operation in ('install', 'run'):
                command = gate.bootstrap.stage_command('/node', '/stage/airship.js', self.root,
                    number, 'FuCli', operation, 'test', compiler_seed='/stage/flatc.js')
                expected = ['/node', '/stage/airship.js', '--use-links', '-f',
                    str(self.root / 'packages/FuCli'), '--flatc-runtime', 'flat', operation, 'test', '-t', 'es6']
                if operation == 'install':
                    expected += ['--flatc-script', '/stage/flatc.js']
                self.assertEqual(command, expected)
                with self.assertRaisesRegex(ValueError, 'explicit generated compiler'):
                    gate.bootstrap.stage_command('/node', '/stage/airship.js', self.root,
                        number, 'FuCli', operation, 'test', jar='/java/flatc.jar')

    def fucli_receipt_case(self):
        # Mocked command observations, never production acceptance or seed review.
        context, run, seen, generated = self.production_fixture_case('FuCli')
        tools = {gate.bootstrap.PRODUCTS[0]: context['policy']['seedSha256'],
                 gate.bootstrap.PRODUCTS[1]: context['policy']['airshipSha256']}
        node = context['directory'] / 'node'
        seed = {'path': str(node), 'sha256': gate.bootstrap.digest(node)}
        return context, run, tools, seed, generated

    def test_fucli_receipt_requires_exact_public_pair_and_tool_selection(self):
        context, run, tools, seed, generated = self.fucli_receipt_case()
        def validate(value):
            gate.validate_production_selection(self.root, value, 'FuCli', tools, seed)
            return gate.validate_production_run(self.root, value, tools[gate.bootstrap.PRODUCTS[0]])
        self.assertEqual(validate(run), gate.scenario_sources(None, context['workspace']))
        mutations = {
            'install-only': lambda value: value['commands'].pop(),
            'run-replaced-by-install': lambda value: value['commands'].__setitem__(1, value['commands'][0]),
            'java-runtime': lambda value: value['commands'][0]['argv'].__setitem__(6, 'java'),
            'java-executable': lambda value: value['commands'][0]['argv'].__setitem__(0, '/java'),
            'compiler-selector': lambda value: value['commands'][0]['argv'].__setitem__(-1, '/other/flatc.js'),
            'group-selector': lambda value: value['commands'][0]['argv'].__setitem__(8, 'main'),
            'workspace': lambda value: value.update(workspace='other/workspace'),
            'escape': lambda value: value.update(workspace='../workspace'),
            'package': lambda value: value.update(package='Flat-Core'),
            'artifact-hash': lambda value: value['artifacts'].update({'test.js': '0' * 64}),
        }
        for name, mutate in mutations.items():
            changed = copy.deepcopy(run)
            mutate(changed)
            with self.subTest(name=name), self.assertRaises(ValueError):
                validate(changed)
        retained = self.root / run['artifact_references']['test.js']['path']
        for path in (context['compiler'], context['runner'], retained):
            original = path.read_bytes()
            path.write_text('stale/substituted bytes')
            with self.subTest(path=path.name), self.assertRaises(ValueError):
                validate(run)
            path.write_bytes(original)

    def test_fucli_rejects_execution_kind_overrides_in_both_readers(self):
        context, run, tools, seed, generated = self.fucli_receipt_case()
        for kind in ('ordinary-stage2-cli', 'java', 'build-only', 'forged'):
            changed = dict(run, execution_kind=kind)
            with self.subTest(kind=kind, reader='selection'), self.assertRaisesRegex(ValueError, 'execution kind'):
                gate.validate_production_selection(self.root, changed, 'FuCli', tools, seed)
            # No dispatch into Flat-Core's special incremental reader is allowed.
            with mock.patch.object(gate, 'validate_incremental_run') as incremental:
                with self.subTest(kind=kind, reader='run'), self.assertRaisesRegex(ValueError, 'execution kind'):
                    gate.validate_production_run(self.root, changed, tools[gate.bootstrap.PRODUCTS[0]])
                incremental.assert_not_called()

    def test_fucli_execution_admission_cannot_be_missing_stale_or_java(self):
        context, run, tools, seed, generated = self.fucli_receipt_case()
        command = run['commands'][1]
        path = self.root / command['admission_reference']['path']
        original = path.read_bytes()
        for record in ({'decision': 'allow', 'command': seed['path'], 'args': ['/stale/test.js']},
                       {'decision': 'allow', 'command': seed['path'], 'args': [str(context['compiler']), 'src']},
                       {'decision': 'allow', 'command': '/java', 'args': ['-jar', '/test.jar']}, None):
            path.write_bytes(original[:command['admission_offset']] +
                             (b'' if record is None else (json.dumps(record) + '\n').encode()))
            # Re-pin both observation and cleanup bindings: content validation,
            # rather than a stale outer hash, must still reject fake execution.
            command['admission_reference']['sha256'] = gate.bootstrap.digest(path)
            cleanup_path = self.root / command['cleanup_reference']['path']
            cleanup = gate.read_json(cleanup_path)
            cleanup['admissions_sha256'] = gate.bootstrap.digest(path)
            self.write(cleanup_path, cleanup)
            command['cleanup_reference']['sha256'] = gate.bootstrap.digest(cleanup_path)
            with self.subTest(record=record), self.assertRaisesRegex(ValueError, 'admission|Java|journal'):
                gate.validate_production_run(self.root, run, tools[gate.bootstrap.PRODUCTS[0]])
        path.write_bytes(original)

    def production_fixture_case(self, package='Airship'):
        self.root = self.root.resolve()
        directory = self.root / 'fixture-production'
        workspace = directory / 'workspace'
        (directory / 'logs').mkdir(parents=True)
        source = workspace / gate.bootstrap.LIFECYCLE_SOURCE
        source.parent.mkdir(parents=True)
        repo = Path(__file__).resolve().parents[3]
        source.write_bytes((repo / gate.bootstrap.LIFECYCLE_SOURCE).read_bytes())
        runner, compiler = directory / 'runner.js', directory / 'compiler.js'
        if package == 'FuCli':
            (directory / 'seeds').mkdir()
            runner, compiler = directory / 'seeds/airship.js', directory / 'seeds/flatc.js'
        runner.write_text('pinned Airship')
        compiler.write_text('pinned compiler')
        policy = {'root': str(workspace), 'airshipSha256': gate.bootstrap.digest(runner),
                  'seedSha256': gate.bootstrap.digest(compiler)}
        policy_path = directory / 'policy.json'
        self.write(policy_path, policy)
        context = {'directory': directory, 'workspace': workspace, 'runner': runner, 'compiler': compiler,
                   'journal': directory / 'admissions.jsonl', 'commands': [], 'policy': policy,
                   'env': {'FLAT_BOOTSTRAP_POLICY': str(policy_path)}}
        generated = workspace / 'packages' / package / 'dist/test.js'
        node = directory / 'node'
        node.write_text('pinned test executable; never executed')
        seeds = {'node': (node, gate.bootstrap.digest(node))}
        seen = []
        def execute(argv, cwd, env, log, journal, **kwargs):
            selected = gate.read_json(Path(env['FLAT_BOOTSTRAP_POLICY']))
            seen.append(copy.deepcopy(selected))
            if 'install' in argv:
                self.assertNotIn('fixtures', selected)
                generated.parent.mkdir(parents=True, exist_ok=True)
                generated.write_text('fresh generated test')
                args = [str(compiler), 'src']
            else:
                args = [str(generated)]
                if package == 'Airship':
                    expected = gate.bootstrap.lifecycle_inventory(workspace, generated)
                    self.assertEqual(selected.get('fixtures'), expected)
                else:
                    self.assertNotIn('fixtures', selected)
            with journal.open('a') as stream:
                stream.write(json.dumps({'decision': 'allow', 'command': str(node), 'args': args}) + '\n')
            log.write_text('suite passed\n')
            cleanup = kwargs['cleanup_observation']
            cleanup.update(pid=42, exit_code=0, wait_completed=True, child_reaped=True, process_group_absent=True)
            if package == 'Airship' and 'run' in argv:
                events = [{'kind': 'hello', 'scope': 'a' * 32, 'pid': pid} for pid in (42, 43)]
                for index, entry in enumerate(selected['fixtures'], 1):
                    identity = {'scope': 'a' * 32, 'pid': 43, 'invocation': index * 2, 'fixture': entry['id']}
                    events.extend([dict(identity, kind='fixture-start'),
                                   dict(identity, kind='fixture-end', outcome=entry['outcome'])])
                self.write(log.with_suffix('.log.scope.json'), {
                    'schema': 'flat.stage.process-scope.v1', 'scope': 'a' * 32,
                    'ownership': 'external-command-group', 'scope_cancelled': False,
                    'hello_count': 2, 'frame_count': len(events), 'events': events,
                    'fixtures_started': 3, 'fixtures_finished': 3, 'cleanup': cleanup,
                    'claim': 'command-scope only; not per-operation descendant cleanup'})
        with mock.patch.object(gate.bootstrap, 'run_command', side_effect=execute):
            run = gate.execute_production(context, package, seeds, None, 10)
        return context, run, seen, generated

    def test_production_airship_run_uses_only_exact_fresh_lifecycle_inventory(self):
        context, run, seen, generated = self.production_fixture_case()
        self.assertNotIn('fixtures', context['policy'])
        self.assertNotIn('fixtures', gate.read_json(Path(context['env']['FLAT_BOOTSTRAP_POLICY'])))
        self.assertEqual(len(seen[1]['fixtures']), 3)
        self.assertEqual([entry['outcome']['exit'] for entry in seen[1]['fixtures']], [0, 7, 0])
        self.assertEqual(gate.validate_production_run(self.root, run, context['policy']['seedSha256']),
                         gate.scenario_sources(None, context['workspace']))

    def test_production_non_airship_run_keeps_default_policy(self):
        context, run, seen, generated = self.production_fixture_case('Flat-Core')
        self.assertTrue(all('fixtures' not in value for value in seen))
        self.assertTrue(all(not any(key.startswith('fixture_') for key in command)
                            for command in run['commands']))

    def test_production_airship_fixture_bindings_reject_tampering(self):
        context, run, seen, generated = self.production_fixture_case()
        command = run['commands'][1]
        policy_path = self.root / command['fixture_policy_reference']['path']
        original = gate.read_json(policy_path)
        def validate():
            return gate.validate_production_run(self.root, run, context['policy']['seedSha256'])
        for field, bad in (('runner', str(context['runner'])), ('runnerSha256', 'b' * 64),
                           ('cwd', str(context['workspace'])), ('scriptSha256', 'b' * 64),
                           ('count', 2), ('lifecycleStep', 2), ('outcome', {'exit': 0, 'signal': None}),
                           ('files', [])):
            changed = copy.deepcopy(original)
            index = 1 if field == 'outcome' else 0
            changed['fixtures'][index][field] = bad
            self.write(policy_path, changed)
            # Even re-pinning a tampered policy must not make it authoritative.
            command['fixture_policy_reference']['sha256'] = gate.bootstrap.digest(policy_path)
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, 'fixture policy'):
                validate()
        self.write(policy_path, original)
        command['fixture_policy_reference']['sha256'] = gate.bootstrap.digest(policy_path)
        scope_path = self.root / command['fixture_scope_reference']['path']
        scope = gate.read_json(scope_path)

        def flatten(value):
            end = value['events'][3]
            end.update(end.pop('outcome'))

        def repeat_identity(value):
            for event in value['events'][4:6]:
                event['invocation'] = 2

        def reorder(value):
            events = value['events']
            events[2:6] = events[4:6] + events[2:4]

        def late_runner(value):
            events = value['events']
            events.insert(2, events.pop(1))

        def same_process(value):
            for event in value['events'][1:]:
                event['pid'] = 42

        for mutate in (flatten, repeat_identity, reorder, late_runner, same_process,
                       lambda v: v['events'][0].update(pid=44),
                       lambda v: v['events'][3].update(outcome=None),
                       lambda v: v['events'][3].update(exit=7),
                       lambda v: v['events'][3].update(signal=None),
                       lambda v: v['events'][3]['outcome'].pop('signal'),
                       lambda v: v['events'][3]['outcome'].pop('exit'),
                       lambda v: v['events'][3]['outcome'].update(exit=False),
                       lambda v: v['events'][3]['outcome'].update(exit=0.0),
                       lambda v: v['events'][3]['outcome'].update(error='ENOENT'),
                       lambda v: v['events'][3]['outcome'].update(signal='SIGTERM'),
                       lambda v: v['events'][5]['outcome'].update(exit=0),
                       lambda v: v['events'][3].update(invocation=True),
                       lambda v: v['events'][3].update(pid=44),
                       lambda v: v['events'][3].update(fixture='airship-lifecycle-1'),
                       lambda v: v['events'][1].update(pid=44),
                       lambda v: v['events'][1].update(outcome={}),
                       lambda v: v['events'].pop(),
                       lambda v: v.update(hello_count=True),
                       lambda v: v.update(fixtures_started=3.0),
                       lambda v: v.update(fixtures_finished=2)):
            changed = copy.deepcopy(scope)
            mutate(changed)
            self.write(scope_path, changed)
            command['fixture_scope_reference']['sha256'] = gate.bootstrap.digest(scope_path)
            with self.subTest(events=changed), self.assertRaises(ValueError):
                validate()
        self.write(scope_path, scope)
        command['fixture_scope_reference']['sha256'] = gate.bootstrap.digest(scope_path)
        generated.write_text('changed runner')
        with self.assertRaisesRegex(ValueError, 'runner changed'):
            validate()
        generated.write_text('fresh generated test')
        source = context['workspace'] / gate.bootstrap.LIFECYCLE_SOURCE
        source.write_text(source.read_text() + '\n// changed reviewed source\n')
        with self.assertRaisesRegex(ValueError, 'reviewed lifecycle'):
            validate()

    def test_production_airship_fixtures_reject_ambiguous_runner_and_default_fixtures(self):
        context, run, seen, generated = self.production_fixture_case()
        for outputs in ({}, {'test.js': gate.bootstrap.digest(generated), 'es6/test.js': 'a' * 64}):
            with self.assertRaisesRegex(ValueError, 'exactly one fresh'):
                gate.airship_fixture_policy(context['workspace'], outputs, context['policy'])
        with self.assertRaisesRegex(ValueError, 'default policy'):
            gate.airship_fixture_policy(context['workspace'], run['artifacts'], dict(context['policy'], fixtures=[]))

    def test_production_run_rechecks_retained_logs_and_artifacts(self):
        directory = self.root / 'measured'
        directory.mkdir()
        workspace = directory / 'workspace'
        workspace.mkdir()
        sources = directory / 'observed-sources.json'
        self.write(sources, self.sources)
        log = directory / 'run.log'
        log.write_text('ordinary successful run\n')
        journal = directory / 'admissions.jsonl'
        journal.write_text(json.dumps({'decision': 'allow', 'command': '/node',
                                       'args': [str(workspace / 'packages/Flat-Core/dist/test.js')]}) + '\n')
        def reference(path):
            return {'path': path.relative_to(self.root).as_posix(), 'sha256': gate.bootstrap.digest(path)}
        command = {'status': 'passed', 'exit_status': 0, 'argv': ['/node', '/airship.js', 'run', 'test'],
                   'log_reference': reference(log),
                   'admission_reference': reference(journal), 'admission_offset': 0, 'admission_count': 1,
                   'persistent': [], 'diagnostic_batches': [], 'compiler_sessions': [], 'lifecycle': []}
        run = {'status': 'passed', 'package': 'Flat-Core', 'workspace': 'measured/workspace',
               'source_receipt': reference(sources), 'sources_sha256': gate.fingerprint(self.sources),
               'artifacts': {'test.js': self.run['artifacts']['test.js']['sha256']},
               'artifact_references': {'test.js': self.run['artifacts']['test.js']},
               'commands': [copy.deepcopy(command), copy.deepcopy(command)]}
        run['commands'][0].update(argv=['/node', '/airship.js', 'install', 'test',
                                          '--flatc-script', '/flatc.js'], compiler_invocations=0)
        for index, observed in enumerate(run['commands']):
            cleanup_path = directory / f'cleanup-{index}.json'
            process = {'pid': 42, 'exit_code': 0, 'wait_completed': True,
                       'child_reaped': True, 'process_group_absent': True}
            self.write(cleanup_path, {'schema': 'flat.dogfood.command-cleanup.v1',
                'scope': 'production-command', 'argv': observed['argv'],
                'log_sha256': observed['log_reference']['sha256'],
                'admissions_sha256': observed['admission_reference']['sha256'],
                'process': process, 'temporary_outputs_after': []})
            observed.update(cleanup_reference=reference(cleanup_path), process_cleanup=process,
                            temporary_outputs_after=[])
        self.assertEqual(gate.validate_production_run(self.root, run, 'a' * 64), self.sources)
        original_argv = copy.deepcopy(run['commands'][1]['argv'])
        # A reviewed hash on the journal does not make an unrelated suite ours.
        journal.write_text(json.dumps({'decision': 'allow', 'command': '/node',
                                       'args': ['/unrelated/dist/test.js']}) + '\n')
        for observed in run['commands']:
            observed['admission_reference'] = reference(journal)
        with mock.patch.object(gate, 'command_cleanup'), self.assertRaisesRegex(
                ValueError, 'Missing generated suite execution admission'):
            gate.validate_production_run(self.root, run, 'a' * 64)
        journal.write_text(json.dumps({'decision': 'allow', 'command': '/node',
            'args': [str(workspace / 'packages/Flat-Core/dist/test.js')]}) + '\n')
        for observed in run['commands']:
            observed['admission_reference'] = reference(journal)
        self.assertEqual(run['commands'][1]['argv'], original_argv)
        for index, observed in enumerate(run['commands']):
            cleanup_path = directory / f'cleanup-{index}.json'
            cleanup = gate.read_json(cleanup_path)
            cleanup['admissions_sha256'] = observed['admission_reference']['sha256']
            self.write(cleanup_path, cleanup)
            observed['cleanup_reference'] = reference(cleanup_path)
        run['commands'][0]['lifecycle'] = [self.lifecycle_sample()]
        with self.assertRaisesRegex(ValueError, 'Lifecycle observations changed'):
            gate.validate_production_run(self.root, run, 'a' * 64)
        run['commands'][0]['lifecycle'] = []
        run['commands'][0]['compiler_invocations'] = 1
        with self.assertRaisesRegex(ValueError, 'admission count mismatch'):
            gate.validate_production_run(self.root, run, 'a' * 64)
        run['commands'][0]['compiler_invocations'] = 0
        run['commands'][1]['admission_count'] = 2
        with self.assertRaisesRegex(ValueError, 'boundary mismatch'):
            gate.validate_production_run(self.root, run, 'a' * 64)
        run['commands'][1]['admission_count'] = 1
        log.write_text('tampered')
        with self.assertRaisesRegex(ValueError, 'changed evidence'):
            gate.validate_production_run(self.root, run, 'a' * 64)

    def test_l21_receipt_schema_and_numbers_fail_closed(self):
        path = self.root / 'unknown-receipt.json'
        for schema in (True, 2.0, 3, '2', None):
            with self.subTest(schema=schema):
                self.write(path, {'schema': schema, 'status': 'passed'})
                with self.assertRaisesRegex(ValueError, 'Unknown evidence receipt schema'):
                    gate.validate_evidence(path, gate.bootstrap.digest(path), self.stages)
        for literal in ('NaN', 'Infinity', '-Infinity'):
            path.write_text('{"schema":2,"measurement":' + literal + '}')
            with self.assertRaisesRegex(ValueError, 'Non-finite'):
                gate.read_json(path)

    def test_l21_unknown_producer_version_is_not_missing_evidence(self):
        log = self.root / 'unknown-version.log'
        for schema in ('flat.compiler.lifecycle.v2', 'flat.compiler.lifecycle.v999'):
            log.write_text(json.dumps({'schema': schema}) + '\n')
            with self.assertRaisesRegex(ValueError, 'Unknown producer schema version'):
                gate.lifecycle_records(log)

    def test_l21_manifest_paths_cannot_alias_evidence(self):
        for name in ('./test.js', 'nested//test.js', 'nested\\test.js', '../test.js', '/test.js'):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, 'Invalid artifact entry'):
                gate.hash_manifest({name: 'a' * 64}, 'artifact')

    def test_l21_exact_stage2_selection_rejects_forged_commands(self):
        directory = self.root / 'selection'
        (directory / 'seeds').mkdir(parents=True)
        workspace = directory / 'workspace'
        workspace.mkdir()
        compiler, runner, node = directory / 'seeds/flatc.js', directory / 'seeds/airship.js', directory / 'node'
        for path in (compiler, runner, node):
            path.write_text(path.name)
        tools = {gate.bootstrap.PRODUCTS[0]: gate.bootstrap.digest(compiler),
                 gate.bootstrap.PRODUCTS[1]: gate.bootstrap.digest(runner)}
        seed = {'path': str(node), 'sha256': gate.bootstrap.digest(node)}
        commands = []
        for operation in ('install', 'run'):
            argv = [str(node), str(runner), '--use-links', '-f', str(workspace / 'packages/Flat-Core'),
                    '--flatc-runtime', 'flat', operation, 'test', '-t', 'es6']
            if operation == 'install':
                argv += ['--flatc-script', str(compiler)]
            commands.append({'argv': argv})
        run = {'package': 'Flat-Core', 'workspace': 'selection/workspace', 'commands': commands}
        self.assertEqual(gate.validate_production_selection(self.root, run, 'Flat-Core', tools, seed), workspace)
        for index, position, replacement in ((0, 0, '/unreviewed/node'), (0, 1, '/other/airship.js'),
                (0, 4, str(workspace / 'packages/Flat-Compiler')), (0, 6, 'java'),
                (0, 10, 'js'), (0, 12, '/other/compiler.js'), (1, 8, 'main')):
            forged = copy.deepcopy(run)
            forged['commands'][index]['argv'][position] = replacement
            with self.subTest(position=position), self.assertRaisesRegex(ValueError, 'command selection mismatch'):
                gate.validate_production_selection(self.root, forged, 'Flat-Core', tools, seed)
        forged = copy.deepcopy(run)
        forged['commands'][0]['argv'] += ['--flatc-runtime', 'java']
        with self.assertRaisesRegex(ValueError, 'command selection mismatch'):
            gate.validate_production_selection(self.root, forged, 'Flat-Core', tools, seed)
        compiler.write_text('stale stage2 bytes')
        with self.assertRaisesRegex(ValueError, 'changed evidence'):
            gate.validate_production_selection(self.root, run, 'Flat-Core', tools, seed)

    def test_l21_source_reference_must_pin_inventory_itself(self):
        observed = self.root / 'observed-sources.json'
        unrelated = self.root / 'unrelated.json'
        self.write(observed, self.sources)
        self.write(unrelated, {'unrelated': True})
        run = {'status': 'passed', 'source_receipt': {'path': 'unrelated.json',
            'sha256': gate.bootstrap.digest(unrelated)}, 'sources_sha256': gate.fingerprint(self.sources)}
        with self.assertRaisesRegex(ValueError, 'reference must identify observed inventory'):
            gate.validate_production_run(self.root, run, 'a' * 64)
        run['source_receipt'] = {'path': 'observed-sources.json', 'sha256': gate.bootstrap.digest(observed)}
        self.write(observed, dict(self.sources, **{'packages/Flat-Core/src/Stale.flat': 'f' * 64}))
        with self.assertRaisesRegex(ValueError, 'changed evidence'):
            gate.validate_production_run(self.root, run, 'a' * 64)

    def test_l21_artifacts_cannot_be_empty_or_omit_executed_suite(self):
        sources = self.root / 'observed-sources.json'
        self.write(sources, self.sources)
        run = {'status': 'passed', 'package': 'Flat-Core', 'workspace': 'workspace',
               'source_receipt': {'path': 'observed-sources.json', 'sha256': gate.bootstrap.digest(sources)},
               'sources_sha256': gate.fingerprint(self.sources)}
        for artifacts in ({}, {'main.js': 'a' * 64}):
            run['artifacts'] = artifacts
            with self.subTest(artifacts=artifacts), self.assertRaises(ValueError):
                gate.validate_production_run(self.root, run, 'a' * 64)

    def test_l21_core_cleanup_cannot_hide_behind_suite_cleanup(self):
        observed = {'process_cleanup': {'wait_completed': True, 'child_reaped': True,
                                       'process_group_absent': True}, 'temporary_outputs_after': []}
        receipt = {'stage2_suites': {'Airship': {'commands': [observed]}},
                   'workloads': {'cold': {'retained_output': {'commands': [dict(observed,
                       temporary_outputs_after=['owned.flat-tmp-stale'])]},
                       'clean': {'commands': [observed]}}}}
        # Comparison fields are present but intentionally do not claim diagnostics.
        for run in receipt['workloads']['cold'].values():
            run.update(artifacts={}, sources_sha256='a' * 64)
        verdict = gate.production_gates(receipt)
        self.assertFalse(verdict['gates']['production-terminal-staging-absent'])

    def test_l21_ordered_cancellation_matrix_excludes_legacy_receipts(self):
        scenarios = ('forward', 'reverse', 'cancel-after-read-forward', 'cancel-after-stage-reverse')
        runs = [{'scenario': scenario, 'capacity': capacity} for scenario in scenarios for capacity in (1, 3)]
        receipt = {'production_driver': {'runs': runs}}
        self.assertTrue(gate.production_gates(receipt)['gates']['production-workload-controlled-schedules'])
        for scenario in ('cancel-after-read', 'cancel-after-stage', 'cancel-after-read-reverse', 'unknown'):
            changed = copy.deepcopy(receipt)
            changed['production_driver']['runs'][4]['scenario'] = scenario
            with self.subTest(scenario=scenario):
                self.assertFalse(gate.production_gates(changed)['gates']['production-workload-controlled-schedules'])
        receipt['production_driver']['runs'].pop()
        self.assertFalse(gate.production_gates(receipt)['gates']['production-workload-controlled-schedules'])

    def test_l21_cancellation_phase_is_independent_of_order_suffix(self):
        for scenario in ('cancel-after-read-forward', 'cancel-after-stage-reverse',
                         'cancel-after-read', 'cancel-after-stage'):
            with self.subTest(scenario=scenario):
                log, arguments, destination, events, report, batch, write = self.driver_log(scenario, 1)
                measured = gate.production_read_records(log, arguments, scenario, 1, 'a' * 64, destination)
                self.assertEqual(measured, report)

    def test_l21_missing_or_unknown_production_evidence_stays_blocked(self):
        receipt = {'schema': 2, 'status': 'passed', 'full_acceptance': True,
                   'ordinary_products': {'products': {'Airship': {}}}}
        verdict = gate.production_gates(receipt)
        self.assertFalse(verdict['full_acceptance'])
        self.assertIn('ordinary-production-products', verdict['blockers'])
        self.assertIn('production-measured-memory-scaling', verdict['blockers'])
        self.assertIn('production-command-reaping', verdict['blockers'])
        self.assertIn('incremental-cold', verdict['blockers'])

    def test_complete_receipt_aggregates_without_executing_tools(self):
        result = self.validate()
        self.assertEqual(result['status'], 'blocked')
        self.assertFalse(result['full_acceptance'])
        self.assertEqual(result['suites'], list(gate.SUITES))

    def test_bootstrap_missing_suite_and_mutated_tool_are_failures(self):
        path = self.stages / 'stage1/manifest.json'
        manifest = gate.read_json(path)
        manifest['commands'] = manifest['commands'][:-1]
        self.write(path, manifest)
        with self.assertRaisesRegex(ValueError, 'Missing bootstrap'):
            self.validate()

    def test_bootstrap_logs_are_bound_to_receipt(self):
        (self.stages / 'stage2/logs/01.log').write_text('changed')
        with self.assertRaisesRegex(ValueError, 'changed evidence'):
            self.validate()

    def test_bootstrap_products_are_bound_to_retained_files(self):
        (self.stages / 'stage1/workspace' / gate.bootstrap.PRODUCTS[0]).write_text('stale')
        with self.assertRaisesRegex(ValueError, 'changed evidence'):
            self.validate()

    def test_missing_suite_never_skips(self):
        del self.value['suites']['Flat-Parser']
        with self.assertRaisesRegex(ValueError, 'Missing run'):
            self.validate()

    def test_missing_lifecycle_never_skips(self):
        del self.value['lifecycle']['children_reaped']
        with self.assertRaisesRegex(ValueError, 'lifecycle'):
            self.validate()

    def test_stale_tool_and_source_evidence_rejected(self):
        for key in ('tools', 'source_manifest_sha256'):
            with self.subTest(key=key):
                saved = self.value[key]
                self.value[key] = {}
                with self.assertRaises(ValueError):
                    self.validate()
                self.value[key] = saved

    def test_modified_artifact_rejected(self):
        (self.root / 'test.js').write_text('stale')
        with self.assertRaisesRegex(ValueError, 'changed evidence'):
            self.validate()

    def test_java_cannot_hide_behind_zero_counter(self):
        entry = self.reference('java.jsonl', json.dumps({
            'decision': 'allow', 'command': '/bin/java', 'args': ['-jar', 'compiler.jar']}) + '\n')
        self.value['core']['subprocess_journal'] = entry
        with self.assertRaisesRegex(ValueError, 'Java invocation'):
            self.validate()

    def test_caught_admission_rejection_is_failure(self):
        self.value['core']['subprocess_journal'] = self.reference(
            'rejected.jsonl', json.dumps({'decision': 'reject', 'command': 'curl', 'args': []}) + '\n')
        with self.assertRaisesRegex(ValueError, 'subprocess admission'):
            self.validate()

    def test_changed_and_removed_must_actually_mutate_sources(self):
        for name in ('changed', 'removed'):
            with self.subTest(name=name):
                saved = self.value['incremental'][name]
                self.value['incremental'][name] = copy.deepcopy(self.value['incremental']['cold'])
                with self.assertRaises(ValueError):
                    self.validate()
                self.value['incremental'][name] = saved

    def test_incremental_and_schedule_outputs_must_match(self):
        other = self.reference('different.js', '// different')
        for run in (self.value['incremental']['warm']['incremental'], self.value['schedules'][1]):
            saved = run['artifacts']['test.js']
            run['artifacts']['test.js'] = other
            with self.assertRaisesRegex(ValueError, 'differ|Schedule-dependent'):
                self.validate()
            run['artifacts']['test.js'] = saved

    def test_serial_only_or_sleep_based_schedules_rejected(self):
        self.value['schedules'][1]['concurrency'] = 1
        with self.assertRaisesRegex(ValueError, 'Serial/parallel'):
            self.validate()
        self.value['schedules'][1]['concurrency'] = 4
        self.value['schedules'][1]['controlled'] = False
        with self.assertRaisesRegex(ValueError, 'controlled'):
            self.validate()

    def test_path_escape_and_symlink_rejected(self):
        for name in ('../escape', '/absolute', 'a/../test.js'):
            with self.subTest(name=name), self.assertRaises(ValueError):
                gate.file_reference(self.root, {'path': name, 'sha256': '0' * 64})
        (self.root / 'linked.js').symlink_to(self.root / 'test.js')
        with self.assertRaisesRegex(ValueError, 'Linked'):
            gate.file_reference(self.root, {'path': 'linked.js', 'sha256': gate.bootstrap.digest(self.root / 'test.js')})

    def test_duplicate_json_keys_and_bad_digest_rejected(self):
        path = self.root / 'duplicate.json'
        path.write_text('{"status":"failed","status":"passed"}')
        with self.assertRaisesRegex(ValueError, 'Duplicate'):
            gate.read_json(path)
        with self.assertRaisesRegex(ValueError, 'digest mismatch'):
            gate.validate_evidence(path, '0' * 64, self.stages)


if __name__ == '__main__':
    unittest.main()
