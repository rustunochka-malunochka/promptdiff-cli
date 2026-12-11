import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import promptdiff


class ConstraintTest(unittest.TestCase):
    def test_detects_must(self):
        self.assertTrue(promptdiff.is_constraint('You must return JSON.'))

    def test_ignores_plain_text(self):
        self.assertFalse(promptdiff.is_constraint('Return JSON.'))


class DiffTest(unittest.TestCase):
    def test_added_line(self):
        result = promptdiff.diff_prompt('a\nb\n', 'a\nb\nc\n')
        self.assertEqual(result.summary.added, 1)
        self.assertEqual(result.summary.removed, 0)
        self.assertEqual(result.changes[0].new_line, 'c')

    def test_whitespace_only_change(self):
        result = promptdiff.diff_prompt('keep   this\n', 'keep this\n')
        self.assertEqual(result.summary.changed, 0)
        self.assertEqual(result.summary.added, 0)
        self.assertEqual(result.summary.removed, 0)

    def test_removed_constraint(self):
        result = promptdiff.diff_prompt(
            'Never use rpc endpoints.\nKeep it short.\n',
            'Keep it short.\n',
        )
        self.assertEqual(result.summary.removed_constraints, 1)
        self.assertTrue(result.changes[0].constraint_removed)

    def test_changed_constraint_to_plain(self):
        result = promptdiff.diff_prompt(
            'Must list rpc endpoints.\n',
            'List rpc endpoints.\n',
        )
        self.assertEqual(result.summary.changed, 1)
        self.assertEqual(result.summary.removed_constraints, 1)

    def test_constraint_reword_keeps_flag(self):
        result = promptdiff.diff_prompt(
            'Must list rpc endpoints.\n',
            'Must list every rpc endpoint.\n',
        )
        self.assertEqual(result.summary.removed_constraints, 0)


class CliTest(unittest.TestCase):
    def _write(self, root, name, text):
        path = Path(root) / name
        path.write_text(text, encoding='utf-8')
        return path

    def test_json_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            old = self._write(tmp, 'old.md', 'You must keep rpc endpoints.\n')
            new = self._write(tmp, 'new.md', 'Keep rpc endpoints.\n')
            buffer = io.StringIO()
            with redirect_stdout(buffer):
                code = promptdiff.main([str(old), str(new), '--json'])
            self.assertEqual(code, 0)
            payload = json.loads(buffer.getvalue())
            self.assertEqual(payload['summary']['removed_constraints'], 1)

    def test_fail_flag(self):
        with tempfile.TemporaryDirectory() as tmp:
            old = self._write(tmp, 'old.md', 'Never use rpc endpoints.\n')
            new = self._write(tmp, 'new.md', 'Use rpc endpoints.\n')
            with redirect_stdout(io.StringIO()):
                code = promptdiff.main(
                    [str(old), str(new), '--fail-on-removed-constraint']
                )
            self.assertEqual(code, 1)

    def test_missing_file_exit_two(self):
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / 'missing.md'
            with redirect_stderr(io.StringIO()):
                code = promptdiff.main([str(missing), str(missing)])
            self.assertEqual(code, 2)


if __name__ == '__main__':
    unittest.main()
