# SPDX-License-Identifier: GPL-3.0-or-later
import tempfile
import unittest
from pathlib import Path

import navigation


class Navigation(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='navigation test ')
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        for tree, folders in [('copy', ['renamed','dir-01']),
                              ('extract', [f'dir-{i:02d}' for i in range(64)])]:
            for folder in folders:
                directory = self.work / tree / folder
                directory.mkdir(parents=True)
                for name in navigation.DOCUMENTS:
                    (directory / name).write_bytes(b'test')

    def test_full(self):
        stats = navigation.browse(self.work, 6, 5, False)
        self.assertEqual(stats, dict(directories=66, metadata=4224,
                                    links=10, previews=264, bytes_read=1056))

    def test_document_link_rejected(self):
        path = self.work / 'extract/dir-00/file-00.txt'
        path.unlink()
        path.symlink_to('file-01.txt')
        with self.assertRaisesRegex(RuntimeError, 'Invalid document'):
            navigation.browse(self.work, 1, 1, True)

    def test_unexpected_entry_rejected(self):
        (self.work / 'copy/renamed/extra').touch()
        with self.assertRaisesRegex(RuntimeError, 'Unexpected document'):
            navigation.browse(self.work, 1, 1, True)

    def test_five_passes(self):
        from unittest.mock import patch
        with patch.object(navigation.time, 'sleep') as sleep:
            result = navigation.run_passes(self.work, 1, 1, False, 5)
        self.assertEqual(sleep.call_count, 4)
        sleep.assert_called_with(2)
        self.assertEqual(result, dict(passes=5, directories=330, metadata=21120,
                                     links=50, previews=1320, bytes_read=5280))

    def test_baseline_no_delay(self):
        from unittest.mock import patch
        with patch.object(navigation.time, 'sleep') as sleep:
            result = navigation.run_passes(self.work, 1, 1, True, 1)
        sleep.assert_not_called()
        self.assertEqual(result['metadata'], 384)

    def test_pass_limits(self):
        for n in (0, -1, 11):
            with self.assertRaises(ValueError):
                navigation.run_passes(self.work, 1, 1, True, n)
