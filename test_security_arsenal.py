"""Tests for the R36 Security Arsenal (deterministic tools + ASVS mapping + chat wiring)."""
import asyncio
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
if (HERE / 'vendor-python').is_dir() and str(HERE / 'vendor-python') not in sys.path:
    sys.path.insert(0, str(HERE / 'vendor-python'))
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import types

# The external tools venv has no GUI deps; chat_bridge imports desktop_runner only for local_runner helpers.
if not getattr(sys.modules.get('webview'), '__file__', None):
    try:
        import webview  # noqa: F401
    except Exception:
        _wv = types.ModuleType('webview')
        _wv.create_window = lambda *a, **k: None
        _wv.start = lambda *a, **k: None
        sys.modules['webview'] = _wv
try:
    import PIL  # noqa: F401
except Exception:
    _pil = types.ModuleType('PIL')
    _pil.ImageGrab = types.SimpleNamespace(grab=lambda *a, **k: None)
    sys.modules['PIL'] = _pil

import arsenal_asvs
import chat_bridge
import security_arsenal as sa

# Test secrets assembled at runtime so this file never contains a secret-shaped literal.
FAKE_SECRET = 'sk-' + 'proj-' + 'AbCdEfGhIjKlMnOpQrStUvWxYz0123456789abcd'
FAKE_API_KEY = 'sK9vQ2mX' + '8rT4zB7w1Yp6Ln3Hd5Gj0Fc2'


class FakeCore:
    def __init__(self, path, name='Fixture Teste'):
        self.path = str(path)
        self.name = name

    def find_target(self, tid):
        if tid != 'fx':
            return None
        return {'id': 'fx', 'name': self.name, 'path': self.path}

    def target_source(self, target):
        return target['path']


def safe_tempdir():
    # Avoid system temp paths containing blocked folder names (AppData) used by local_access.
    return tempfile.TemporaryDirectory(prefix='arsenal-test-', dir=str(HERE))


import tempfile  # noqa: E402


def write_fixture(root: Path) -> None:
    root.mkdir(parents=True, exist_ok=True)
    (root / 'vulnerable.py').write_text(
        'import os, subprocess, hashlib, yaml, requests\n'
        'API_KEY = ' + repr(FAKE_SECRET) + '\n'
        'def run(cmd):\n'
        '    os.system(cmd)\n'
        '    subprocess.Popen(cmd, shell=True)\n'
        '    eval(cmd)\n'
        '    return hashlib.md5(cmd.encode()).hexdigest()\n'
        'def load(data):\n'
        '    return yaml.load(data)\n'
        'def fetch(url):\n'
        '    return requests.get(url, verify=False, timeout=5)\n'
        'def q(db, name):\n'
        '    return db.execute("SELECT * FROM users WHERE name = \'%s\'" % name)\n',
        encoding='utf-8')
    (root / 'clean.py').write_text('def add(a, b):\n    return a + b\n', encoding='utf-8')
    (root / 'secrets_notes.py').write_text(
        'service_api_key = ' + repr(FAKE_API_KEY) + '\n', encoding='utf-8')
    (root / 'requirements.txt').write_text('requests==2.19.0\nurllib3==1.24.1\n', encoding='utf-8')
    tests = root / 'tests'
    tests.mkdir(exist_ok=True)
    (tests / 'test_sample.py').write_text(
        'def test_ok():\n    assert 1 + 1 == 2\n\n'
        'def test_fail_expected():\n    assert 1 + 1 == 3\n',
        encoding='utf-8')


class AsvsTests(unittest.TestCase):
    def test_dataset_shape_and_mapping(self):
        reqs, chapters = arsenal_asvs.load()
        self.assertEqual(len(reqs), 345)
        self.assertEqual(len(chapters), 17)
        results = {
            'semgrep': {'status': 'ok', 'assessed': True, 'findings': [
                {'rule': 'fivedays-python-sql-dynamic', 'file': 'a.py', 'line': 3,
                 'message': 'SQL dinamico', 'severity': 'ERROR', 'asvs': ['V1.2.4', 'V1.2.5', 'VX.9']},
            ]},
            'gitleaks': {'status': 'ok', 'assessed': True, 'findings': []},
            'dependabot': {'status': 'ok', 'assessed': False, 'engine': 'osv-native', 'findings': []},
            'pytest': {'status': 'ok', 'summary': {'tests': 2, 'passed': 1, 'failed': 1, 'errors': 0, 'skipped': 0}},
        }
        asvs = arsenal_asvs.status_for_reports(results)
        self.assertEqual(asvs['total_requirements'], 345)
        by_id = {r['req_id']: r for r in asvs['requirements']}
        self.assertEqual(by_id['V1.2.4']['status'], 'alerta')
        self.assertEqual(by_id['V1.2.4']['tools'], ['semgrep'])
        self.assertEqual(by_id['V1.2.5']['status'], 'alerta')
        # semgrep clean rules still give partial evidence on the remaining mapped requirements
        self.assertEqual(by_id['V3.2.2']['status'], 'evidencia_parcial')
        self.assertEqual(by_id['V13.3.1']['status'], 'evidencia_parcial')
        # dependabot was not assessed (no components): must not claim partial evidence
        self.assertEqual(by_id['V15.2.1']['status'], 'nao_verificado')
        self.assertEqual(asvs['levels']['L1']['total'], 70)
        self.assertEqual(asvs['levels']['L2']['total'], 253)
        self.assertEqual(asvs['levels']['L3']['total'], 345)
        self.assertEqual(sum(asvs['counts'].values()), 345)
        self.assertIsNotNone(asvs['test_evidence'])
        self.assertEqual(asvs['test_evidence']['failed'], 1)
        self.assertNotIn('VX.9', by_id)

    def test_filter_and_markdown(self):
        data = arsenal_asvs.filter_requirements(level='1')
        self.assertEqual(data['returned'], 70)
        self.assertEqual(len(data['chapters']), 17)
        chapter = arsenal_asvs.filter_requirements(chapter='V13')
        self.assertGreater(chapter['returned'], 0)
        self.assertTrue(all(r['chapter_id'] == 'V13' for r in chapter['requirements']))
        query = arsenal_asvs.filter_requirements(query='password')
        self.assertGreater(query['returned'], 0)
        with self.assertRaises(ValueError):
            arsenal_asvs.filter_requirements(level='abc')
        report = {'generated_at': '2026-01-01T00:00:00+00:00', 'target': {'name': 'Alvo', 'kind': 'pasta'},
                  'tools_requested': ['semgrep', 'asvs'], 'results': {'semgrep': {'status': 'ok', 'total': 0, 'findings': []}},
                  'limits': ['limite'], 'asvs': arsenal_asvs.status_for_reports({})}
        md = arsenal_asvs.render_markdown(report)
        self.assertIn('CC BY-SA 4.0', md)
        self.assertIn('Checklist completo', md)
        self.assertIn('nao_verificado', md)


class RequestPolicyTests(unittest.TestCase):
    def test_validate_request(self):
        tools, run_tests = sa.validate_request({'target_id': 'fx', 'owner_confirmed': True, 'tools': ['asvs', 'semgrep']})
        self.assertEqual(tools, ['semgrep', 'asvs'])
        self.assertFalse(run_tests)
        tools, run_tests = sa.validate_request({'target_id': 'fx', 'owner_confirmed': True, 'tools': ['pytest'], 'run_tests': True})
        self.assertEqual(tools, ['pytest'])
        self.assertTrue(run_tests)
        for bad in (
            {'target_id': 'fx', 'owner_confirmed': False, 'tools': ['asvs']},
            {'target_id': 'fx', 'owner_confirmed': True, 'tools': []},
            {'target_id': 'fx', 'owner_confirmed': True, 'tools': ['nmap']},
            {'target_id': 'fx', 'owner_confirmed': True, 'tools': ['pytest']},
            {'target_id': 'fx', 'owner_confirmed': True, 'tools': ['asvs'], 'extra': 1},
            {'target_id': 'fx', 'owner_confirmed': True, 'tools': ['semgrep', 'asvs', 'gitleaks', 'dependabot', 'pytest', 'x']},
        ):
            with self.assertRaises(ValueError):
                sa.validate_request(bad)

    def test_plan_chat_tools(self):
        meta = {'target': 'Alvo', 'target_id': 'fx', 'scope': 'static-only'}
        self.assertEqual(sa.plan_chat_tools({'include_target': True, 'owner_confirmed': True}, 'revise a seguranca do projeto', meta),
                         ['semgrep', 'gitleaks', 'dependabot', 'asvs'])
        self.assertEqual(sa.plan_chat_tools({'include_target': True, 'owner_confirmed': True}, 'o que faz a funcao somar?', meta), [])
        # auto-routing needs target confirmation
        self.assertEqual(sa.plan_chat_tools({'include_target': False, 'owner_confirmed': True}, 'revise a seguranca', meta), [])
        self.assertEqual(sa.plan_chat_tools({'include_target': True, 'owner_confirmed': False}, 'revise a seguranca', meta), [])
        # explicit selection
        self.assertEqual(sa.plan_chat_tools({'security_tools': ['gitleaks']}, 'pergunta qualquer', meta),
                         ['gitleaks', 'asvs'])
        self.assertEqual(sa.plan_chat_tools({'security_tools': []}, 'pergunta', meta), [])
        with self.assertRaises(ValueError):
            sa.plan_chat_tools({'security_tools': ['pytest']}, 'pergunta', meta)
        self.assertEqual(sa.plan_chat_tools({'security_tools': ['pytest'], 'run_tests': True}, 'pergunta', meta),
                         ['pytest', 'asvs'])
        with self.assertRaises(ValueError):
            sa.plan_chat_tools({'security_tools': ['asvs']}, 'pergunta', None)
        with self.assertRaises(ValueError):
            sa.plan_chat_tools({'security_tools': ['nope']}, 'pergunta', meta)
        # run_tests alone never triggers pytest or any tool
        self.assertEqual(sa.plan_chat_tools({'run_tests': True, 'include_target': True, 'owner_confirmed': True}, 'rode os testes', meta), [])


class ManifestTests(unittest.TestCase):
    def test_parsers_and_collect(self):
        rows, seen = [], set()
        sa._parse_requirements('# c\nrequests[security]==2.19.0\nfoo>=1.0\n-r other.txt\nurllib3===1.24.1 # x\n', 'requirements.txt', rows, seen)
        self.assertEqual([(r['name'], r['version']) for r in rows], [('requests', '2.19.0'), ('urllib3', '1.24.1')])
        lock = {'lockfileVersion': 3, 'packages': {
            '': {'name': 'root', 'version': '1.0.0'},
            'node_modules/lodash': {'version': '4.17.15'},
            'node_modules/@types/node': {'version': '18.0.0'},
            'node_modules/link': {'link': True, 'version': '1.0.0'},
        }}
        sa._parse_package_lock(json.dumps(lock), 'package-lock.json', rows, seen)
        names = [(r['ecosystem'], r['name'], r['version']) for r in rows]
        self.assertIn(('npm', 'lodash', '4.17.15'), names)
        self.assertIn(('npm', '@types/node', '18.0.0'), names)
        self.assertNotIn(('npm', 'link', '1.0.0'), names)
        cargo = '[[package]]\nname = "localcrate"\nversion = "0.1.0"\n\n[[package]]\nname = "time"\nversion = "0.1.44"\nsource = "registry+https://github.com/rust-lang/crates.io-index"\n'
        sa._parse_cargo_lock(cargo, 'Cargo.lock', rows, seen)
        self.assertIn(('crates.io', 'time', '0.1.44'), [(r['ecosystem'], r['name'], r['version']) for r in rows])
        self.assertNotIn('localcrate', [r['name'] for r in rows])
        gomod = 'module example.com/app\n\ngo 1.22\n\nrequire (\n\tgithub.com/fatih/color v1.7.0\n\tgolang.org/x/sys v0.1.0 // indirect\n)\nrequire rsc.io/quote v1.5.2\n'
        sa._parse_go_mod(gomod, 'go.mod', rows, seen)
        pkg = [(r['ecosystem'], r['name'], r['version']) for r in rows]
        self.assertIn(('Go', 'github.com/fatih/color', 'v1.7.0'), pkg)
        self.assertIn(('Go', 'rsc.io/quote', 'v1.5.2'), pkg)
        pyproject = ('[project]\nname = "app"\ndependencies = [\n  "Django==3.2.0",\n  "requests>=2.0",\n]\n'
                     '[tool.poetry.dependencies]\npython = "^3.12"\nflask = "2.3.2"\n')
        sa._parse_pyproject(pyproject, 'pyproject.toml', rows, seen)
        pip_names = [(r['name'], r['version']) for r in rows if r['ecosystem'] == 'PyPI']
        self.assertIn(('Django', '3.2.0'), pip_names)
        self.assertIn(('flask', '2.3.2'), pip_names)
        pyproject_only = sorted((r['name'], r['version']) for r in rows
                                if r['ecosystem'] == 'PyPI' and r['manifest'] == 'pyproject.toml')
        self.assertEqual(pyproject_only, [('Django', '3.2.0'), ('flask', '2.3.2')])
        pipfile = json.dumps({'default': {'requests': {'version': '==2.31.0'}}, 'develop': {'pytest': {'version': '==8.0.0'}}})
        sa._parse_pipfile_lock(pipfile, 'Pipfile.lock', rows, seen)
        pip_names = [(r['name'], r['version']) for r in rows if r['ecosystem'] == 'PyPI']
        self.assertIn(('requests', '2.31.0'), pip_names)
        self.assertIn(('pytest', '8.0.0'), pip_names)
        # dedupe
        before = len(rows)
        sa._add_pkg(rows, seen, 'PyPI', 'Requests', '2.31.0', 'other')
        self.assertEqual(len(rows), before)
        with safe_tempdir() as td:
            root = Path(td)
            (root / 'requirements.txt').write_text('requests==2.19.0\n', encoding='utf-8')
            (root / 'requirements-dev.txt').write_text('pytest==9.0.0\n', encoding='utf-8')
            inv = sa.collect_packages(root)
            self.assertEqual({p['name'] for p in inv['packages']}, {'requests', 'pytest'})
            self.assertEqual(sorted(inv['manifests']), ['requirements-dev.txt', 'requirements.txt'])
            self.assertFalse(inv['truncated'])

    def test_dependabot_output_parser(self):
        sample = (
            '- type: update_dependency_list\n'
            '  expect:\n'
            '    data:\n'
            '      dependencies:\n'
            '        - name: lodash\n'
            '          version: 4.17.15\n'
            '- type: create_pull_request\n'
            '  expect:\n'
            '    data:\n'
            '      dependencies:\n'
            '        - name: lodash\n'
            '          previous-version: 4.17.15\n'
            '          version: 4.17.21\n'
            '          requirements:\n'
            '            - file: package.json\n'
            '      updated-dependency-files:\n'
            '        - content: SECRET_FILE_CONTENT_MARKER\n'
            '          name: package-lock.json\n'
            '      pr-title: Bump lodash from 4.17.15 to 4.17.21\n'
            '- type: update_pull_request\n'
            '  expect:\n'
            '    data:\n'
            '      dependency-names:\n'
            '        - minimist\n'
            '- type: record_update_job_error\n'
            '  expect:\n'
            '    data:\n'
            '      error-type: dependency_file_not_found\n'
        )
        parsed = sa.parse_dependabot_output(sample)
        self.assertIn({'name': 'lodash', 'previous': '4.17.15', 'version': '4.17.21', 'type': 'create_pull_request'}, parsed['updates'])
        self.assertIn('minimist', parsed['dependency_names'])
        self.assertIn('dependency_file_not_found', parsed['errors'])
        self.assertNotIn('SECRET_FILE_CONTENT_MARKER', json.dumps(parsed))


class OsvTests(unittest.TestCase):
    def test_osv_native_mapping_and_failure(self):
        with safe_tempdir() as td:
            root = Path(td)
            (root / 'requirements.txt').write_text('requests==2.19.0\n', encoding='utf-8')

            def fake_http(url, payload, timeout=20):
                self.assertEqual(url, 'https://api.osv.dev/v1/querybatch')
                query = payload['queries'][0]
                self.assertEqual(query['package'], {'name': 'requests', 'ecosystem': 'PyPI'})
                return {'results': [{'vulns': [{
                    'id': 'GHSA-test-1234', 'aliases': ['CVE-2018-18074'],
                    'summary': 'Sensitive information leak', 'database_specific': {'severity': 'HIGH'},
                    'affected': [{'package': {'name': 'requests', 'ecosystem': 'PyPI'},
                                  'ranges': [{'events': [{'introduced': '0'}, {'fixed': '2.20.0'}]}]}],
                }]}]}

            with mock.patch.object(sa, '_osv_http', side_effect=fake_http):
                res = sa.run_osv_native(root)
            self.assertEqual(res['status'], 'ok')
            self.assertEqual(res['engine'], 'osv-native')
            self.assertTrue(res['assessed'])
            self.assertEqual(res['total'], 1)
            f = res['findings'][0]
            self.assertEqual(f['rule'], 'GHSA-test-1234')
            self.assertEqual(f['severity'], 'ERROR')
            self.assertEqual(f['asvs'], ['V15.2.1'])
            self.assertEqual(f['package'], 'requests')
            self.assertEqual(f['fixed_versions'], ['2.20.0'])
            self.assertIn('CVE-2018-18074', f['message'])
            self.assertNotIn('Line', f)

            with mock.patch.object(sa, '_osv_http', side_effect=OSError('network down')):
                bad = sa.run_osv_native(root)
            self.assertEqual(bad['status'], 'error')
            self.assertFalse(bad['assessed'])
            self.assertIn('OSV.dev indisponivel', bad['error'])

    def test_dependabot_core_failure_falls_back(self):
        with safe_tempdir() as td:
            root = Path(td)
            (root / 'requirements.txt').write_text('requests==2.19.0\n', encoding='utf-8')
            with mock.patch.object(sa, 'dependabot_engine', return_value={'engine': 'dependabot-core', 'available': True, 'docker': True, 'reason': 'ok'}), \
                 mock.patch.object(sa, '_run_dependabot_core', return_value={'ok': False, 'error': 'docker daemon unreachable', 'findings': [], 'notes': []}), \
                 mock.patch.object(sa, '_osv_http', return_value={'results': [{'vulns': []}]}):
                res = sa.run_dependabot(root, sa.inspect_target(root))
            self.assertEqual(res['engine'], 'osv-native')
            self.assertEqual(res['fallback_from'], 'dependabot-core')
            self.assertTrue(any('Dependabot Core falhou' in w for w in res['warnings']))
            self.assertIn(res['status'], ('ok', 'error'))

    def test_dependabot_core_success_shape(self):
        core_out = (
            '- type: create_pull_request\n'
            '  expect:\n'
            '    data:\n'
            '      dependencies:\n'
            '        - name: urllib3\n'
            '          previous-version: 1.24.1\n'
            '          version: 1.26.5\n'
        )
        with safe_tempdir() as td:
            root = Path(td)
            (root / 'requirements.txt').write_text('urllib3==1.24.1\n', encoding='utf-8')
            with mock.patch.object(sa, 'dependabot_engine', return_value={'engine': 'dependabot-core', 'available': True, 'docker': True, 'reason': 'ok'}), \
                 mock.patch.object(sa, '_run_dependabot_core', return_value={'ok': True, 'findings': [sa._finding('dependabot', 'dependabot-security-update', 'dependency', 'WARNING', 'requirements.txt', None, 'urllib3 1.24.1 -> 1.26.5', ['V15.2.1'], package='urllib3', engine='dependabot-core')], 'total': 1, 'managers': ['pip'], 'notes': []}):
                res = sa.run_dependabot(root, sa.inspect_target(root))
            self.assertEqual(res['engine'], 'dependabot-core')
            self.assertEqual(res['total'], 1)
            parsed = sa.parse_dependabot_output(core_out)
            self.assertEqual(parsed['updates'][0]['name'], 'urllib3')


class EvidenceTests(unittest.TestCase):
    def make_report(self, n_findings=12):
        findings = [sa._finding('semgrep', 'fivedays-rule-%d' % i, 'injection', 'ERROR', 'src/file%d.py' % i, i + 1,
                                'Mensagem longa de exemplo numero %d com detalhe suficiente para ocupar espaco no orcamento.' % i,
                                ['V1.2.4', 'V1.2.5']) for i in range(n_findings)]
        return {
            'id': 'abcdef123456', 'generated_at': '2026-01-01T00:00:00+00:00',
            'target': {'name': 'Alvo'}, 'tools_requested': ['semgrep', 'dependabot', 'asvs'],
            'results': {
                'semgrep': {'status': 'ok', 'engine': 'semgrep-ce', 'total': n_findings, 'findings': findings},
                'dependabot': {'status': 'ok', 'engine': 'osv-native', 'total': 1, 'assessed': True,
                               'inventory': {'count': 3, 'manifests': ['requirements.txt']},
                               'findings': [sa._finding('dependabot', 'GHSA-x', 'dependency', 'WARNING', 'requirements.txt', None,
                                                        'pkg 1.0: vulnerabilidade conhecida (corrigido em 1.2) ' + FAKE_SECRET, ['V15.2.1'], package='pkg')]},
            },
            'asvs': arsenal_asvs.status_for_reports({}),
            'limits': list(sa.LIMITS_BASE),
        }

    def test_evidence_fit_keeps_findings_and_redacts(self):
        report = self.make_report()
        ev = sa.report_to_evidence(report)
        size = len(json.dumps(ev, ensure_ascii=False, separators=(',', ':')))
        self.assertLessEqual(size, sa.EVIDENCE_MAX_CHARS)
        self.assertGreater(len(ev['ferramentas']['semgrep']['achados']), 0)
        self.assertIn('asvs', ev)
        self.assertFalse(any('_all_achados' in row for row in ev['ferramentas'].values()))
        dumped = json.dumps(ev, ensure_ascii=False)
        self.assertNotIn(FAKE_SECRET, dumped)
        self.assertIn('[redigido]', dumped)
        compact = sa.compact_evidence(ev, 1500)
        self.assertLessEqual(len(json.dumps(compact, ensure_ascii=False, separators=(',', ':'))), 1500)
        text = sa.evidence_text(ev, 2300)
        self.assertLessEqual(len(text), 2300)
        self.assertIn('Semgrep: status=ok', text)
        self.assertIn('ASVS 5.0.0', text)
        self.assertNotIn(FAKE_SECRET, text)

    def test_evidence_tokens_one_shot(self):
        ev = {'ferramentas': {}, 'alvo': 'x'}
        token = sa.issue_evidence_token(ev)
        self.assertEqual(sa.consume_evidence(token), ev)
        with self.assertRaises(ValueError):
            sa.consume_evidence(token)
        with self.assertRaises(ValueError):
            sa.consume_evidence('')
        with mock.patch.object(sa, 'EVIDENCE_TTL', -1):
            expired = sa.issue_evidence_token(ev)
        with self.assertRaises(ValueError):
            sa.consume_evidence(expired)

    def test_clean_redaction(self):
        text = sa._clean('valor ' + FAKE_SECRET + '\x00\nfim')
        self.assertNotIn(FAKE_SECRET, text)
        self.assertIn('[redigido]', text)
        self.assertNotIn('\x00', text)


class BridgeTests(unittest.TestCase):
    OPTIONS = [{'id': 'local:x', 'label': 'Local / x', 'provider': 'ollama', 'model': 'x', 'cloud': False, 'available': True}]
    TURNS = [{'id': 'local:x', 'messages': [{'role': 'user', 'content': 'Explique os achados.'}]}]

    def test_prepare_consumes_evidence_and_prompt_injects(self):
        ev = {'origem': 'Arsenal', 'alvo': 'Alvo', 'ferramentas': {'semgrep': {'status': 'ok', 'total': 2}}}
        token = sa.issue_evidence_token(ev)
        checked, review, opts, evidence = chat_bridge.prepare({'turns': self.TURNS, 'review': False, 'evidence_token': token}, options=self.OPTIONS)
        self.assertEqual(evidence, ev)
        self.assertFalse(review)
        self.assertIn('local:x', opts)
        with self.assertRaises(ValueError):
            chat_bridge.prepare({'turns': self.TURNS, 'review': False, 'evidence_token': token}, options=self.OPTIONS)
        prompt = chat_bridge.prompt_for(checked[0]['messages'], evidence)
        self.assertIn('FiveDays Security Arsenal tool evidence', prompt)
        self.assertIn('"semgrep"', prompt)
        self.assertIn('Never invent findings', prompt)
        with self.assertRaises(ValueError):
            chat_bridge.prepare({'turns': self.TURNS, 'review': False, 'evidence_token': 123}, options=self.OPTIONS)
        with self.assertRaises(ValueError):
            chat_bridge.prepare({'turns': self.TURNS, 'review': False, 'evidence_token': token, 'x': 1}, options=self.OPTIONS)

    def test_prepare_without_evidence_stays_4_tuple(self):
        checked, review, opts, evidence = chat_bridge.prepare({'turns': self.TURNS, 'review': True}, options=self.OPTIONS)
        self.assertIsNone(evidence)
        self.assertTrue(review)
        self.assertNotIn('Security Arsenal', chat_bridge.prompt_for(self.TURNS[0]['messages']))

    def test_local_provider_receives_evidence_as_system_data(self):
        ev = {'ferramentas': {'gitleaks': {'status': 'ok', 'total': 2}}}
        captured = {}

        def fake_query(port, path, payload=None, timeout=3):
            captured['payload'] = payload
            return {'message': {'content': 'Resposta baseada nas evidencias.'}}

        out = chat_bridge.run_local({'model': 'm', 'provider': 'ollama'}, self.TURNS[0]['messages'], ev, query=fake_query)
        self.assertEqual(out, 'Resposta baseada nas evidencias.')
        system = captured['payload']['messages'][0]
        self.assertEqual(system['role'], 'system')
        self.assertIn('FiveDays Security Arsenal tool evidence', system['content'])
        self.assertIn('"gitleaks"', system['content'])
        self.assertIn('never invent', system['content'].lower())
        self.assertEqual(captured['payload']['messages'][1]['content'], 'Explique os achados.')

    def test_handle_run_threads_evidence(self):
        seen = []

        def fake_run_local(option, messages, evidence=None):
            seen.append(evidence)
            return 'ok'

        opts = {o['id']: o for o in self.OPTIONS}
        async def fake_review(question, answers, evidence=None):
            seen.append(evidence)
            return {'label': 'FiveDays', 'status': 'ok', 'answer': 'sintese'}

        with mock.patch.object(chat_bridge, 'run_local', side_effect=fake_run_local), \
             mock.patch.object(chat_bridge, 'review_local', side_effect=fake_review):
            results = asyncio.run(chat_bridge.handle_run(self.TURNS, True, opts, {'alvo': 'x'}))
        self.assertEqual(len(results), 2)
        self.assertEqual(results[0]['answer'], 'ok')
        self.assertEqual(results[1]['answer'], 'sintese')
        self.assertEqual(seen, [{'alvo': 'x'}, {'alvo': 'x'}])

    def test_bridge_stage_http_contract(self):
        try:
            from starlette.applications import Starlette
            from starlette.testclient import TestClient
        except Exception:
            self.skipTest('starlette TestClient indisponivel')
        app = Starlette()
        chat_bridge.install(app)
        client = TestClient(app)
        ev = {'alvo': 'Alvo', 'ferramentas': {}}
        token = sa.issue_evidence_token(ev)
        with mock.patch.object(chat_bridge, 'available', return_value=self.OPTIONS):
            r = client.post('/api/chat-bridge/prepare', json={'turns': self.TURNS, 'review': False, 'evidence_token': token},
                            headers={'origin': 'http://testserver'})
            self.assertEqual(r.status_code, 200, r.text)
            data = r.json()
            self.assertTrue(data['evidence_attached'])
            self.assertTrue(data['token'])
            staged = chat_bridge.STAGED.pop(data['token'])
            self.assertEqual(staged[4], ev)
            bad = client.post('/api/chat-bridge/prepare', json={'turns': self.TURNS, 'review': False, 'evidence_token': token},
                              headers={'origin': 'http://testserver'})
            self.assertEqual(bad.status_code, 400)
            self.assertIn('Evidencia', bad.json()['error'])
            no_origin = client.post('/api/chat-bridge/prepare', json={'turns': self.TURNS, 'review': False})
            self.assertEqual(no_origin.status_code, 403)


class HttpArsenalTests(unittest.TestCase):
    def test_status_catalog_and_run_contract(self):
        try:
            from starlette.applications import Starlette
            from starlette.testclient import TestClient
        except Exception:
            self.skipTest('starlette TestClient indisponivel')
        with safe_tempdir() as td:
            root = Path(td)
            write_fixture(root)
            core = FakeCore(root)
            app = Starlette()
            sa.install(app, core)
            client = TestClient(app)
            s = client.get('/api/arsenal/status')
            self.assertEqual(s.status_code, 200)
            tools = {t['id']: t for t in s.json()['tools']}
            self.assertEqual(set(tools), set(sa.ALLOWED_TOOLS))
            self.assertTrue(tools['asvs']['available'])
            self.assertEqual(tools['semgrep']['rules'], 20)
            self.assertTrue(tools['pytest']['executes_target'])
            self.assertTrue(tools['pytest']['needs_consent'])
            self.assertFalse(tools['pytest']['chat_auto'])
            cat = client.get('/api/arsenal/catalog?level=1')
            self.assertEqual(cat.status_code, 200)
            self.assertEqual(cat.json()['returned'], 70)
            self.assertEqual(client.get('/api/arsenal/catalog?level=x').status_code, 400)

            body = {'target_id': 'fx', 'owner_confirmed': True, 'tools': ['asvs']}
            no_origin = client.post('/api/arsenal/run', json=body)
            self.assertEqual(no_origin.status_code, 403)
            with mock.patch.object(sa, 'REPORTS_DIR', root / '.reports'):
                bad = client.post('/api/arsenal/run', json={'target_id': 'fx', 'owner_confirmed': True, 'tools': ['pytest']},
                                  headers={'origin': 'http://testserver'})
                self.assertEqual(bad.status_code, 400)
                bad2 = client.post('/api/arsenal/run', json={'target_id': 'fx', 'owner_confirmed': True, 'tools': ['asvs'], 'x': 1},
                                   headers={'origin': 'http://testserver'})
                self.assertEqual(bad2.status_code, 400)
                ok = client.post('/api/arsenal/run', json=body, headers={'origin': 'http://testserver'})
                self.assertEqual(ok.status_code, 200, ok.text)
                data = ok.json()
                self.assertEqual(len(data['id']), 12)
                self.assertEqual(data['asvs']['total_requirements'], 345)
                self.assertNotIn('requirements', data['asvs'])
                self.assertTrue(data['evidence_token'])
                self.assertEqual(data['evidence_expires_seconds'], sa.EVIDENCE_TTL)
                self.assertIn('nao_verificado', data['evidence']['asvs']['contagens'])
                rid = data['id']
                stored = client.get('/api/arsenal/report/' + rid)
                self.assertEqual(stored.status_code, 200)
                self.assertIn('requirements', stored.json()['asvs'])
                md = client.get('/api/arsenal/report/' + rid + '?format=md')
                self.assertEqual(md.status_code, 200)
                self.assertIn('CC BY-SA 4.0', md.text)
                self.assertIn('text/markdown', md.headers['content-type'])
                listing = client.get('/api/arsenal/reports')
                self.assertEqual(listing.status_code, 200)
                self.assertIn(rid, [r['id'] for r in listing.json()['reports']])
                self.assertEqual(client.get('/api/arsenal/report/zzzzzzzzzzzz').status_code, 404)
                # evidence token from HTTP run can be consumed by chat bridge
                consumed = sa.consume_evidence(data['evidence_token'])
                self.assertEqual(consumed['alvo'], 'Fixture Teste')
            # cleanup staged evidence/report files
            with sa._EVIDENCE_LOCK:
                sa._EVIDENCE.clear()

    def test_execute_rejects_bad_targets(self):
        with safe_tempdir() as td:
            root = Path(td)
            write_fixture(root)
            core = FakeCore(root)
            with self.assertRaises(ValueError):
                sa.execute(core, 'fx', False, ['asvs'])
            with self.assertRaises(ValueError):
                sa.execute(core, 'fx', True, [])
            with self.assertRaises(ValueError):
                sa.execute(core, 'fx', True, ['pytest'])
            with self.assertRaises(ValueError):
                sa.execute(core, 'missing', True, ['asvs'])
            # runtime dir itself cannot be the target
            runtime_core = FakeCore(sa._runtime_dir())
            with self.assertRaises(ValueError):
                sa.execute(runtime_core, 'fx', True, ['asvs'])
            # lock contention
            self.assertTrue(sa.RUN_LOCK.acquire(blocking=False))
            try:
                with self.assertRaises(ValueError):
                    sa.execute(core, 'fx', True, ['asvs'])
            finally:
                sa.RUN_LOCK.release()


@unittest.skipUnless(sa._semgrep_exe().is_file() and sa._gitleaks_exe().is_file() and sa._python_exe().is_file(),
                     'runtime do Arsenal ausente (tools-runtime)')
class RealToolTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = safe_tempdir()
        cls.root = Path(cls._tmp.name)
        write_fixture(cls.root)

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def test_semgrep_real_findings(self):
        res = sa.run_semgrep(self.root)
        self.assertEqual(res['status'], 'ok', res.get('error'))
        self.assertEqual(res['engine'], 'semgrep-ce')
        rules = {f['rule'] for f in res['findings']}
        self.assertIn('fivedays-python-eval-exec', rules)
        self.assertIn('fivedays-python-sql-dynamic', rules)
        self.assertIn('fivedays-python-yaml-unsafe-load', rules)
        self.assertIn('fivedays-python-tls-verify-false', rules)
        self.assertIn('fivedays-python-weak-hash', rules)
        for f in res['findings']:
            self.assertNotIn('Extra', f)
            self.assertNotIn('Lines', f)
            self.assertFalse(str(f['file']).startswith(str(self.root)))
            self.assertTrue(f['asvs'])
        self.assertNotIn('fivedays', json.dumps([f.get('message') for f in res['findings']]))

    def test_gitleaks_real_redaction(self):
        res = sa.run_gitleaks(self.root)
        self.assertEqual(res['status'], 'ok', res.get('error'))
        self.assertTrue(res['redacted'])
        self.assertTrue(res['assessed'])
        self.assertGreaterEqual(res['total'], 1)
        for f in res['findings']:
            self.assertEqual(f['asvs'], ['V13.3.1'])
            self.assertEqual(f['file'], 'secrets_notes.py')
            self.assertNotIn('Secret', f)
            self.assertNotIn('Match', f)
            self.assertNotIn('Line', f)
        self.assertNotIn(FAKE_SECRET, json.dumps(res))
        self.assertNotIn(FAKE_API_KEY, json.dumps(res))

    def test_pytest_real_counts_only(self):
        res = sa.run_pytest(self.root)
        self.assertEqual(res['status'], 'ok', res.get('error'))
        self.assertEqual(res['summary'], {'tests': 2, 'passed': 1, 'failed': 1, 'errors': 0, 'skipped': 0})
        self.assertEqual(res['total'], 1)
        names = [f['message'] for f in res['findings']]
        self.assertTrue(any('test_fail_expected' in n for n in names))
        self.assertNotIn('assert', json.dumps(res['findings']).lower())
        self.assertNotIn('Traceback', json.dumps(res))

    def test_execute_full_pipeline_and_evidence(self):
        with safe_tempdir() as reports:
            with mock.patch.object(sa, 'REPORTS_DIR', Path(reports) / 'reports'), \
                 mock.patch.object(sa, '_osv_http', return_value={'results': [{'vulns': []}, {'vulns': []}]}):
                report = sa.execute(FakeCore(self.root), 'fx', True, ['semgrep', 'gitleaks', 'dependabot', 'pytest', 'asvs'], run_tests=True)
                loaded = sa.load_report(report['id'])
            self.assertEqual(report['tools_requested'], ['semgrep', 'gitleaks', 'dependabot', 'pytest', 'asvs'])
            res = report['results']
            self.assertEqual(res['semgrep']['status'], 'ok')
            self.assertEqual(res['gitleaks']['status'], 'ok')
            self.assertEqual(res['pytest']['summary']['failed'], 1)
            asvs = report['asvs']
            self.assertGreater(asvs['counts']['alerta'], 0)
            self.assertIsNotNone(asvs['test_evidence'])
            self.assertGreater(asvs['levels']['L1']['alerta'], 0)
            ev = report['evidence']
            self.assertLessEqual(len(json.dumps(ev, ensure_ascii=False, separators=(',', ':'))), sa.EVIDENCE_MAX_CHARS)
            self.assertIn('semgrep', ev['ferramentas'])
            self.assertIn('pytest', ev['ferramentas'])
            self.assertIn('testes=2', ev['ferramentas']['pytest']['resumo'])
            self.assertTrue(any('Pytest' in x for x in report['limits']))
            self.assertNotIn(FAKE_SECRET, json.dumps(report, ensure_ascii=False))
            self.assertNotIn(FAKE_API_KEY, json.dumps(report, ensure_ascii=False))
            self.assertEqual(loaded['id'], report['id'])
            self.assertIsInstance(sa.compact_report(report)['asvs']['counts'], dict)
            self.assertNotIn('requirements', sa.compact_report(report)['asvs'])
            # evidence_text used by local chat stays bounded and readable
            text = sa.evidence_text(ev, 2300)
            self.assertLessEqual(len(text), 2300)
            self.assertIn('Gitleaks', text)

    def test_empty_target_does_not_claim_coverage(self):
        with safe_tempdir() as td:
            root = Path(td)
            g = sa.run_gitleaks(root)
            self.assertEqual(g['status'], 'ok')
            s = sa.run_semgrep(root)
            self.assertEqual(s['status'], 'ok')
            self.assertFalse(s['assessed'])
            asvs = arsenal_asvs.status_for_reports({'semgrep': s, 'gitleaks': g})
            self.assertEqual(asvs['counts']['evidencia_parcial'], 0)


if __name__ == '__main__':
    unittest.main(verbosity=2)
