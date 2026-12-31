"""Attribute call sites are syntactic evidence only; no target binding is inferred."""
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from graph_adapters import scan
import graph_engine as ge
from graph_store import apply_patches, logical_hash
from contextlib import closing
from graph_access import execute_query


class AttributeCallReferenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def scan_files(self, files):
        for relative, text in files.items():
            path = self.root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding='utf-8')
        result = scan(self.root, 'testns')
        self.assertEqual(result['status'], 'pass')
        return result, {p['source']['metadata']['path']: p for p in result['patches']}

    def test_attribute_call_records_path_line_owner_and_name_without_binding(self):
        _, patches = self.scan_files({
            'a.py': (
                'def target():\n'
                '    return 1\n'
                '\n'
                'class Box:\n'
                '    def method(self):\n'
                '        return self.target()\n'
                '\n'
                'def caller():\n'
                '    return target()\n'
            )
        })
        patch = patches['a.py']
        nodes = {n['id']: n for n in patch['nodes']}
        edges = patch['edges']

        attribute_refs = [n for n in patch['nodes'] if n['kind'] == 'attribute_call_reference']
        self.assertEqual(len(attribute_refs), 1)
        ref = attribute_refs[0]
        self.assertEqual(ref['label'], 'target')
        self.assertEqual(ref['properties']['path'], 'a.py')
        self.assertEqual(ref['properties']['line'], 6)
        self.assertEqual(ref['properties']['attribute_name'], 'target')
        self.assertEqual(ref['properties']['resolution'], 'syntactic attribute call site; receiver target not resolved')

        method_owner = next(n for n in patch['nodes'] if n['kind'] == 'function' and n['label'] == 'Box.method')
        self.assertEqual(ref['properties']['owner'], method_owner['id'])
        self.assertTrue(any(
            e['source'] == method_owner['id'] and e['target'] == ref['id'] and e['relation'] == 'calls_reference'
            for e in edges
        ))
        self.assertFalse(any(
            e['source'] == ref['id'] and e['relation'] == 'may_resolve_to'
            for e in edges
        ))

        # Existing bare-call facts and inferred lexical resolution remain intact.
        bare_refs = [
            n for n in patch['nodes']
            if n['kind'] == 'symbol_reference' and n['properties']['path'] == 'a.py' and n['properties']['line'] == 9
        ]
        self.assertEqual(len(bare_refs), 1)
        bare = bare_refs[0]
        self.assertEqual(bare['label'], 'target')
        self.assertEqual(bare['properties']['resolution'], 'syntactic call site')
        caller_owner = next(n for n in patch['nodes'] if n['kind'] == 'function' and n['label'] == 'caller')
        self.assertEqual(bare['properties'].get('owner', caller_owner['id']), caller_owner['id'])
        target_symbol = next(n for n in patch['nodes'] if n['kind'] == 'function' and n['label'] == 'target')
        self.assertTrue(any(
            e['source'] == caller_owner['id'] and e['target'] == bare['id'] and e['relation'] == 'calls_reference'
            for e in edges
        ))
        self.assertTrue(any(
            e['source'] == bare['id'] and e['target'] == target_symbol['id'] and e['relation'] == 'may_resolve_to'
            for e in edges
        ))
        self.assertIn('symbol_reference', {n['kind'] for n in nodes.values()})

    def test_attribute_call_does_not_invent_cross_file_binding_and_preserves_structure(self):
        _, patches = self.scan_files({
            'pkg/a.py': 'def helper():\n    return 1\n',
            'pkg/b.py': 'import a\n\ndef caller():\n    return a.helper()\n',
        })
        a_patch, b_patch = patches['pkg/a.py'], patches['pkg/b.py']

        # Definitions and directory containment still come from the existing adapter.
        helper = next(n for n in a_patch['nodes'] if n['kind'] == 'function' and n['label'] == 'helper')
        self.assertIn(helper['id'], {e['target'] for e in a_patch['edges'] if e['relation'] == 'defines'})
        a_file = next(n for n in a_patch['nodes'] if n['kind'] == 'file')
        self.assertTrue(any(
            e['target'] == a_file['id'] and e['relation'] == 'contains'
            for e in a_patch['edges']
        ))

        # Import declarations remain syntax-only module records.
        module = next(n for n in b_patch['nodes'] if n['kind'] == 'module' and n['label'] == 'a')
        b_file = next(n for n in b_patch['nodes'] if n['kind'] == 'file')
        self.assertTrue(any(
            e['source'] == b_file['id'] and e['target'] == module['id'] and e['relation'] == 'imports'
            for e in b_patch['edges']
        ))

        refs = [n for n in b_patch['nodes'] if n['kind'] == 'attribute_call_reference']
        self.assertEqual(len(refs), 1)
        ref = refs[0]
        self.assertEqual(ref['properties']['path'], 'pkg/b.py')
        self.assertEqual(ref['properties']['line'], 4)
        self.assertEqual(ref['properties']['attribute_name'], 'helper')
        caller = next(n for n in b_patch['nodes'] if n['kind'] == 'function' and n['label'] == 'caller')
        self.assertEqual(ref['properties']['owner'], caller['id'])
        self.assertFalse(any(
            e['source'] == ref['id'] and e['relation'] == 'may_resolve_to'
            for e in b_patch['edges']
        ))
        self.assertNotIn(helper['id'], {e['target'] for e in b_patch['edges']})

    def test_dynamic_and_chained_attribute_calls_stay_distinct_and_unresolved(self):
        _, patches = self.scan_files({
            'c.py': (
                'def caller():\n'
                '    a = factory().run()\n'
                '    return other.value() + self.target()\n'
            )
        })
        patch = patches['c.py']
        refs = [n for n in patch['nodes'] if n['kind'] == 'attribute_call_reference']
        self.assertEqual(len(refs), 3)
        self.assertEqual(len({n['id'] for n in refs}), 3)
        by_line = sorted((n['properties']['line'], n['properties']['attribute_name']) for n in refs)
        self.assertEqual(by_line, [(2, 'run'), (3, 'target'), (3, 'value')])
        for ref in refs:
            self.assertFalse(any(
                e['source'] == ref['id'] and e['relation'] == 'may_resolve_to'
                for e in patch['edges']
            ))
        bare = [n for n in patch['nodes'] if n['kind'] == 'symbol_reference']
        self.assertEqual(len(bare), 1)
        self.assertEqual(bare[0]['properties']['line'], 2)
        self.assertEqual(bare[0]['label'], 'factory')

    def test_repeated_same_name_chain_gets_distinct_ids_and_graph_store_rows(self):
        result, patches = self.scan_files({
            'chain.py': 'def caller(obj):\n    return obj.repeat().repeat()\n',
        })
        patch = patches['chain.py']
        refs = [n for n in patch['nodes'] if n['kind'] == 'attribute_call_reference']
        self.assertEqual(len(refs), 2)
        self.assertEqual(len({n['id'] for n in refs}), 2)
        self.assertEqual([n['label'] for n in refs], ['repeat', 'repeat'])

        db = self.root / 'chain.db'
        ge.init_db(db)
        apply_patches(db, result['patches'])
        stats = execute_query(db, {'operation': 'stats'})
        self.assertEqual(stats['kinds']['attribute_call_reference'], 2)
        self.assertEqual(stats['relations']['calls_reference'], 2)

    def test_distinct_same_line_calls_keep_distinct_ids_and_graph_store_rows(self):
        result, patches = self.scan_files({
            'same_line.py': (
                'def caller(obj, other):\n'
                '    return obj.repeat() + other.repeat()\n'
            ),
        })
        patch = patches['same_line.py']
        refs = [n for n in patch['nodes'] if n['kind'] == 'attribute_call_reference']
        self.assertEqual(len(refs), 2)
        self.assertEqual(len({n['id'] for n in refs}), 2)
        self.assertEqual([n['label'] for n in refs], ['repeat', 'repeat'])

        db = self.root / 'same_line.db'
        ge.init_db(db)
        apply_patches(db, result['patches'])
        stats = execute_query(db, {'operation': 'stats'})
        self.assertEqual(stats['kinds']['attribute_call_reference'], 2)
        self.assertEqual(stats['relations']['calls_reference'], 2)

    def test_reapplying_same_attribute_patch_preserves_count_and_logical_digest(self):
        result, _ = self.scan_files({'x.py': 'def caller(obj):\n    return obj.repeat().repeat()\n'})
        db = self.root / 'graph.db'
        ge.init_db(db)
        apply_patches(db, result['patches'])
        with closing(ge.connect(db)) as con:
            before = logical_hash(con)
        apply_patches(db, result['patches'])
        with closing(ge.connect(db)) as con:
            self.assertEqual(logical_hash(con), before)
        stats = execute_query(db, {'operation': 'stats'})
        self.assertEqual(stats['kinds']['attribute_call_reference'], 2)
        self.assertEqual(stats['relations']['calls_reference'], 2)

    def test_attribute_reference_patch_applies_without_consumers_breaking(self):
        result, _ = self.scan_files({'x.py': 'def caller():\n    return obj.method()\n'})
        db = self.root / 'graph.db'
        ge.init_db(db)
        apply_patches(db, result['patches'])
        stats = execute_query(db, {'operation': 'stats'})
        self.assertEqual(stats['kinds']['attribute_call_reference'], 1)
        self.assertEqual(stats['relations']['calls_reference'], 1)


if __name__ == '__main__':
    unittest.main()
