"""The fingerprint refresh names the live Source tree and leaves row statuses."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / 'tools/refresh_coverage_fingerprint.py'
FACETS = ('campaign_path', 'regional_fidelity', 'full_mechanics')


def sample(digest):
    return {
        'schema_version': 1,
        'defect_crosswalk': [{
            'id': 'decoy',
            'commit': 'do-not-touch',
            'scope': 'do-not-touch',
            'source_sha256': 'f' * 64,
            'summary': 'keep this row',
        }],
        'snapshot': {
            'commit': 'a' * 40,
            'source_sha256': digest,
            'policy_date': '2026-11-20',
            'source_revision': 'af519899719f0754965776faac0e836a3b906e6d',
            'scope': 'old scope',
            'acceptance_context': 'main-5.5b-accepted-hardware-safe-latency-open',
            'review_document': {'path': 'docs/x.json', 'sha256': 'b' * 64},
            'previous_snapshot': {
                'commit': 'c' * 40,
                'source_sha256': 'd' * 64,
                'scope': 'older scope',
            },
        },
        'accepted_milestone_rows': [],
        'rows': [{
            'id': 'system:release',
            'campaign_path': {'implementation': 'indexed', 'verification': 'unreviewed'},
            'regional_fidelity': {'implementation': 'partial', 'verification': 'host'},
            'full_mechanics': {'implementation': 'integrated', 'verification': 'sdk_scoped'},
        }],
        'evidence': {'proof': {'sha256': 'e' * 64, 'path': 'docs/x.json', 'kind': 'source'}},
    }


def statuses(document):
    found = []
    for row in document['rows']:
        for facet in FACETS:
            state = row[facet]
            found.append((row['id'], facet, state['implementation'], state['verification']))
    return found


class RefreshCoverageFingerprintTests(unittest.TestCase):
    def test_check_fails_until_refresh_and_statuses_stay(self):
        from tools.harness.run import fingerprint
        with tempfile.TemporaryDirectory() as folder:
            project = Path(folder)
            (project / 'Source').mkdir()
            (project / 'Source/hello.lua').write_text('return 1\n')
            matrix = project / 'matrix.json'
            stale = '0' * 64
            original = sample(stale)
            matrix.write_text(json.dumps(original, indent=2) + '\n')
            failed = self.run_tool('--check', '--project', str(project), '--matrix', str(matrix))
            self.assertEqual(failed.returncode, 1)
            self.assertIn('Source fingerprint differs', failed.stderr)
            wrote = self.run_tool(
                '--project', str(project), '--matrix', str(matrix),
                '--revision', '1' * 40, '--reason', 'the fixture tree',
            )
            self.assertEqual(wrote.returncode, 0, wrote.stderr)
            document = json.loads(matrix.read_text())
            self.assertEqual(document['snapshot']['source_sha256'], fingerprint(project))
            self.assertEqual(document['snapshot']['commit'], '1' * 40)
            self.assertEqual(document['defect_crosswalk'], original['defect_crosswalk'])
            self.assertIn(stale, document['snapshot']['scope'])
            self.assertEqual(document['snapshot']['previous_snapshot'], original['snapshot']['previous_snapshot'])
            self.assertEqual(statuses(document), statuses(original))
            self.assertEqual(document['evidence'], original['evidence'])
            self.assertEqual(document['accepted_milestone_rows'], [])
            before = matrix.read_text()
            again = self.run_tool(
                '--project', str(project), '--matrix', str(matrix),
                '--revision', '2' * 40, '--reason', 'a different reason',
            )
            self.assertEqual(again.returncode, 0, again.stderr)
            self.assertEqual(matrix.read_text(), before)
            checked = self.run_tool('--check', '--project', str(project), '--matrix', str(matrix))
            self.assertEqual(checked.returncode, 0)

    def run_tool(self, *args):
        return subprocess.run(
            [sys.executable, str(TOOL), *args],
            cwd=ROOT, text=True, capture_output=True, check=False,
        )


if __name__ == '__main__':
    unittest.main()
