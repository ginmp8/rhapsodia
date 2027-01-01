"""Supplemental scope-shadowing call resolution cases. Fixture code is parsed, never executed."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.environ.get('GRAPH_SCRIPTS', str(Path(__file__).resolve().parents[1] / 'scripts')))
from graph_adapters import scan


class ExtraShadowingScopeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def scan_source(self, source, name='m.py'):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(source, encoding='utf-8')
        result = scan(self.root, 'scope-extra-test')
        self.assertEqual(result['status'], 'pass')
        return next(p for p in result['patches'] if p['source']['metadata']['path'] == name)

    def references(self, patch, kind, line, label, path='m.py'):
        return [
            n for n in patch['nodes']
            if n['kind'] == kind
            and n['properties'].get('path') == path
            and n['properties'].get('line') == line
            and n['label'] == label
        ]

    def reference(self, patch, kind, line, label, path='m.py'):
        matches = self.references(patch, kind, line, label, path)
        self.assertEqual(len(matches), 1, (kind, path, line, label))
        return matches[0]

    def symbol(self, patch, label, kind='function'):
        matches = [n for n in patch['nodes'] if n['kind'] == kind and n['label'] == label]
        self.assertEqual(len(matches), 1, (kind, label))
        return matches[0]

    def inferred_edges(self, patch, ref):
        return [
            e for e in patch['edges']
            if e['source'] == ref['id'] and e['relation'] == 'may_resolve_to'
        ]

    def assert_resolves_only(self, patch, ref, label, kind='function'):
        target = self.symbol(patch, label, kind)
        edges = self.inferred_edges(patch, ref)
        self.assertEqual(
            len(edges), 1,
            (ref['label'], ref['properties'].get('line'), label),
        )
        self.assertEqual(
            edges[0]['target'], target['id'],
            (ref['label'], ref['properties'].get('line'), label),
        )
        return target

    def assert_unknown(self, patch, ref, forbidden=()):
        edges = self.inferred_edges(patch, ref)
        self.assertEqual(len(edges), 0, (ref['label'], ref['properties'].get('line')))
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

    def assert_call_owner(self, patch, ref, owner):
        edges = [
            e for e in patch['edges']
            if e['target'] == ref['id'] and e['relation'] == 'calls_reference'
        ]
        self.assertEqual(
            len(edges), 1,
            (ref['label'], ref['properties'].get('line'), owner['label']),
        )
        self.assertEqual(
            edges[0]['source'], owner['id'],
            (ref['label'], ref['properties'].get('line'), owner['label']),
        )

    def test_inner_implicit_closure_over_dynamic_outer_shadow_is_unknown(self):
        patch = self.scan_source(
            'def target():\n'
            '    return 0\n'
            '\n'
            'def outer():\n'
            '    target = factory()\n'
            '    def inner():\n'
            '        return target()\n'
        )
        ref = self.reference(patch, 'symbol_reference', 7, 'target')
        module_target = self.symbol(patch, 'target')
        self.assert_unknown(patch, ref, forbidden=(module_target,))

    def test_local_import_target_call_is_unknown(self):
        patch = self.scan_source(
            'def target():\n'
            '    return 0\n'
            '\n'
            'def run():\n'
            '    from mod import target\n'
            '    return target()\n'
        )
        ref = self.reference(patch, 'symbol_reference', 6, 'target')
        module_target = self.symbol(patch, 'target')
        self.assert_unknown(patch, ref, forbidden=(module_target,))

    def test_except_handler_target_call_is_unknown(self):
        patch = self.scan_source(
            'def target():\n'
            '    return 0\n'
            '\n'
            'def run():\n'
            '    try:\n'
            '        pass\n'
            '    except Exception as target:\n'
            '        target()\n'
        )
        ref = self.reference(patch, 'symbol_reference', 8, 'target')
        module_target = self.symbol(patch, 'target')
        self.assert_unknown(patch, ref, forbidden=(module_target,))

    def test_comprehension_subscript_target_call_keeps_module_edge(self):
        patch = self.scan_source(
            'def target():\n'
            '    return 0\n'
            '\n'
            'def run(items):\n'
            '    return [0 for a[target()] in items]\n'
        )
        ref = self.reference(patch, 'symbol_reference', 5, 'target')
        self.assert_resolves_only(patch, ref, 'target')

    def test_comprehension_element_target_is_unknown_but_iterable_resolves(self):
        patch = self.scan_source(
            'def target():\n'
            '    return 0\n'
            '\n'
            'def run():\n'
            '    return [target() for target in target()]\n'
        )
        refs = self.references(patch, 'symbol_reference', 5, 'target')
        self.assertEqual(len(refs), 2)
        self.assertEqual(len({ref['id'] for ref in refs}), 2)
        module_target = self.symbol(patch, 'target')

        by_ref = [(ref, self.inferred_edges(patch, ref)) for ref in refs]
        resolved_pairs = [(ref, edges) for ref, edges in by_ref if edges]
        unknown_pairs = [(ref, edges) for ref, edges in by_ref if not edges]
        self.assertEqual(len(resolved_pairs), 1)
        self.assertEqual(len(unknown_pairs), 1)

        _, resolved_edges = resolved_pairs[0]
        self.assertEqual(len(resolved_edges), 1)
        self.assertEqual(resolved_edges[0]['target'], module_target['id'])

        unknown_ref, _ = unknown_pairs[0]
        self.assert_unknown(patch, unknown_ref, forbidden=(module_target,))

    def test_inner_global_target_resolves_module_not_outer(self):
        patch = self.scan_source(
            'def target():\n'
            '    return 0\n'
            '\n'
            'def outer():\n'
            '    def target():\n'
            '        return 1\n'
            '\n'
            '    def inner():\n'
            '        global target\n'
            '        return target()\n'
        )
        module_target = self.symbol(patch, 'target')
        outer_targets = [
            n for n in patch['nodes']
            if n['kind'] == 'function'
            and n['label'] != 'target'
            and n['label'].rsplit('.', 1)[-1] == 'target'
        ]
        self.assertEqual(len(outer_targets), 1)
        outer_target = outer_targets[0]
        self.assertNotEqual(outer_target['id'], module_target['id'])

        ref = self.reference(patch, 'symbol_reference', 10, 'target')
        self.assert_resolves_only(patch, ref, 'target')
        self.assertFalse(any(
            e['source'] == ref['id'] and e['target'] == outer_target['id']
            for e in patch['edges']
        ))

    def test_function_parameter_default_resolves_module_but_body_is_shadowed(self):
        patch = self.scan_source(
            'def target(): return 0\n'
            'def run(target=target()):\n'
            '    target()\n'
        )
        module_target = self.symbol(patch, 'target')
        run = self.symbol(patch, 'run')

        default_ref = self.reference(patch, 'symbol_reference', 2, 'target')
        self.assert_call_owner(patch, default_ref, run)
        self.assertEqual(
            self.assert_resolves_only(patch, default_ref, 'target')['id'],
            module_target['id'],
        )

        body_ref = self.reference(patch, 'symbol_reference', 3, 'target')
        self.assert_call_owner(patch, body_ref, run)
        self.assert_unknown(patch, body_ref, forbidden=(module_target,))

    def test_method_default_resolves_class_target_but_body_resolves_module(self):
        patch = self.scan_source(
            'def target(): return 0\n'
            'class Box:\n'
            '    def target(self): return 1\n'
            '    def run(self, value=target()):\n'
            '        target()\n'
        )
        module_target = self.symbol(patch, 'target')
        box_target = self.symbol(patch, 'Box.target')
        box_run = self.symbol(patch, 'Box.run')

        default_ref = self.reference(patch, 'symbol_reference', 4, 'target')
        self.assert_call_owner(patch, default_ref, box_run)
        self.assertEqual(
            self.assert_resolves_only(patch, default_ref, 'Box.target')['id'],
            box_target['id'],
        )

        body_ref = self.reference(patch, 'symbol_reference', 5, 'target')
        self.assert_call_owner(patch, body_ref, box_run)
        self.assertEqual(
            self.assert_resolves_only(patch, body_ref, 'target')['id'],
            module_target['id'],
        )

    def test_nested_function_default_resolves_outer_target_not_module(self):
        patch = self.scan_source(
            'def target(): return 0\n'
            'def outer():\n'
            '    def target(): return 1\n'
            '    def inner(value=target()): pass\n'
        )
        module_target = self.symbol(patch, 'target')
        outer_target = self.symbol(patch, 'outer.target')
        inner = self.symbol(patch, 'outer.inner')
        self.assertNotEqual(outer_target['id'], module_target['id'])

        ref = self.reference(patch, 'symbol_reference', 4, 'target')
        self.assert_call_owner(patch, ref, inner)
        self.assertEqual(
            self.assert_resolves_only(patch, ref, 'outer.target')['id'],
            outer_target['id'],
        )

    def test_nested_comprehension_subscript_target_keeps_outer_module_edge(self):
        for inner in ('target', 'x'):
            with self.subTest(inner=inner):
                patch = self.scan_source(
                    'def target(): return 0\n'
                    'def run(items, other):\n'
                    f'    return [target() for a[tuple(target for {inner} in other)] in items]\n'
                )
                module_target = self.symbol(patch, 'target')
                run = self.symbol(patch, 'run')
                ref = self.reference(patch, 'symbol_reference', 3, 'target')
                self.assert_call_owner(patch, ref, run)
                self.assertEqual(
                    self.assert_resolves_only(patch, ref, 'target')['id'],
                    module_target['id'],
                )

    def test_multiline_comprehension_element_unknown_and_iterable_resolves_by_line(self):
        patch = self.scan_source(
            'def target(): return 0\n'
            'def run():\n'
            '    return [\n'
            '        target()\n'
            '        for target in target()\n'
            '    ]\n'
        )
        module_target = self.symbol(patch, 'target')
        run = self.symbol(patch, 'run')

        element_ref = self.reference(patch, 'symbol_reference', 4, 'target')
        self.assert_call_owner(patch, element_ref, run)
        self.assert_unknown(patch, element_ref, forbidden=(module_target,))

        iterable_ref = self.reference(patch, 'symbol_reference', 5, 'target')
        self.assert_call_owner(patch, iterable_ref, run)
        self.assertEqual(
            self.assert_resolves_only(patch, iterable_ref, 'target')['id'],
            module_target['id'],
        )


if __name__ == '__main__':
    unittest.main()
