"""Scope-shadowing call resolution cases. Fixture code is parsed, never executed."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.environ.get('GRAPH_SCRIPTS', str(Path(__file__).resolve().parents[1] / 'scripts')))
from graph_adapters import scan


class ShadowingScopeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def scan_source(self, source, name='m.py'):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(source, encoding='utf-8')
        result = scan(self.root, 'scope-test')
        self.assertEqual(result['status'], 'pass')
        return next(p for p in result['patches'] if p['source']['metadata']['path'] == name)

    def reference(self, patch, kind, line, label, path='m.py'):
        matches = [
            n for n in patch['nodes']
            if n['kind'] == kind
            and n['properties'].get('path') == path
            and n['properties'].get('line') == line
            and n['label'] == label
        ]
        self.assertEqual(len(matches), 1, (kind, path, line, label))
        return matches[0]

    def symbol(self, patch, label, kind='function'):
        matches = [n for n in patch['nodes'] if n['kind'] == kind and n['label'] == label]
        self.assertEqual(len(matches), 1, (kind, label))
        return matches[0]

    def assert_resolves(self, patch, ref, label, kind='function'):
        target = self.symbol(patch, label, kind)
        edges = [
            e for e in patch['edges']
            if e['source'] == ref['id'] and e['relation'] == 'may_resolve_to'
        ]
        self.assertTrue(
            any(e['target'] == target['id'] for e in edges),
            (ref['label'], ref['properties'].get('line'), label),
        )
        return target

    def assert_unknown(self, patch, ref, forbidden=()):
        inferred = [
            e for e in patch['edges']
            if e['source'] == ref['id'] and e['relation'] == 'may_resolve_to'
        ]
        self.assertEqual(inferred, [], (ref['label'], ref['properties'].get('line')))
        for target in forbidden:
            self.assertFalse(any(
                e['source'] == ref['id'] and e['target'] == target['id']
                for e in patch['edges']
            ))
        resolution = ref['properties'].get('resolution', '').lower()
        self.assertTrue(
            any(token in resolution for token in ('syntactic', 'unresolved', 'unknown', 'not resolved')),
            resolution,
        )

    def test_enclosing_scope_shadow_with_nonlocal_is_not_module_binding(self):
        patch = self.scan_source(
            'def target():\n'
            '    return 0\n'
            '\n'
            'def outer():\n'
            '    target = make_target()\n'
            '    def inner():\n'
            '        nonlocal target\n'
            '        return target()\n'
        )
        ref = self.reference(patch, 'symbol_reference', 8, 'target')
        module_target = self.symbol(patch, 'target')
        self.assert_unknown(patch, ref, forbidden=(module_target,))

    def test_explicit_global_resolves_module_while_local_shadow_stays_unknown(self):
        patch = self.scan_source(
            'def target():\n'
            '    return 0\n'
            '\n'
            'def local_user():\n'
            '    target = make_target()\n'
            '    return target()\n'
            '\n'
            'def global_user():\n'
            '    global target\n'
            '    return target()\n'
        )
        local_ref = self.reference(patch, 'symbol_reference', 6, 'target')
        global_ref = self.reference(patch, 'symbol_reference', 10, 'target')
        module_target = self.symbol(patch, 'target')
        self.assert_unknown(patch, local_ref, forbidden=(module_target,))
        self.assert_resolves(patch, global_ref, 'target')

    def test_class_scope_is_not_a_lexical_function_scope(self):
        patch = self.scan_source(
            'def target():\n'
            '    return 0\n'
            '\n'
            'class Box:\n'
            '    def target(self):\n'
            '        return 1\n'
            '\n'
            '    def helper(self):\n'
            '        return 2\n'
            '\n'
            '    def run(self):\n'
            '        return target() + helper()\n'
        )
        module_target = self.symbol(patch, 'target')
        box_target = self.symbol(patch, 'Box.target')
        box_helper = self.symbol(patch, 'Box.helper')

        target_ref = self.reference(patch, 'symbol_reference', 12, 'target')
        self.assert_resolves(patch, target_ref, 'target')
        self.assertFalse(any(
            e['source'] == target_ref['id'] and e['target'] == box_target['id']
            for e in patch['edges']
        ))

        helper_ref = self.reference(patch, 'symbol_reference', 12, 'helper')
        self.assert_unknown(patch, helper_ref, forbidden=(box_helper,))

    def test_comprehension_target_shadows_only_inside_comprehension(self):
        patch = self.scan_source(
            'def target():\n'
            '    return 0\n'
            '\n'
            'def run(items):\n'
            '    values = [target() for target in items]\n'
            '    return target()\n'
        )
        module_target = self.symbol(patch, 'target')
        inside = self.reference(patch, 'symbol_reference', 5, 'target')
        after = self.reference(patch, 'symbol_reference', 6, 'target')
        self.assert_unknown(patch, inside, forbidden=(module_target,))
        self.assert_resolves(patch, after, 'target')

    def test_module_direct_call_resolves_but_attribute_call_stays_unknown(self):
        patch = self.scan_source(
            'def target():\n'
            '    return 1\n'
            '\n'
            'target()\n'
            '\n'
            'def caller(obj):\n'
            '    return obj.target()\n'
        )
        direct = self.reference(patch, 'symbol_reference', 4, 'target')
        attribute = self.reference(patch, 'attribute_call_reference', 7, 'target')
        module_target = self.symbol(patch, 'target')
        self.assert_resolves(patch, direct, 'target')
        self.assert_unknown(patch, attribute, forbidden=(module_target,))


if __name__ == '__main__':
    unittest.main()
