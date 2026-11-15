import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import make_demo_data
import run_tool
from validate_registry import validate_pipeline


class Tools(unittest.TestCase):
    def test_adapter_notation_and_shell_characters_remain_single_arguments(self):
        tool = run_tool.load_tool('cutadapt-single')
        values = run_tool.resolve(tool, dict(reads='input with spaces.fastq', trimmed='out.fastq', report='report.txt', adapter3='A{10}; touch unexpected'), check_files=False)
        argv = run_tool.arguments(tool, values)
        self.assertEqual(argv[argv.index('-a') + 1], 'A{10}; touch unexpected')
        self.assertEqual(argv[-1], 'input with spaces.fastq')
        self.assertNotIn('-g', argv)
        self.assertNotIn('-M', argv)

    def test_paired_tail_trimming_uses_both_mates_and_r2_flag(self):
        tool = run_tool.load_tool('cutadapt-paired')
        values = run_tool.resolve(tool, dict(read1='r1.fastq', read2='r2.fastq', trimmed1='o1.fastq', trimmed2='o2.fastq', report='report.txt', cut2=-10), check_files=False)
        argv = run_tool.arguments(tool, values)
        self.assertEqual(argv[argv.index('-U') + 1], '-10')
        self.assertEqual(argv[-2:], ['r1.fastq', 'r2.fastq'])
        self.assertIn('-p', argv)

    def test_reject_invalid_values_and_overwriting_input(self):
        tool = run_tool.load_tool('cutadapt-single')
        defaults = dict(reads='in.fastq', trimmed='out.fastq', report='report.txt')
        for overrides in ({'quality': 100}, {'threads': 0}, {'threads': True}, {'max_length': 5, 'min_length': 10}, {'trimmed': 'in.fastq'}, {'extra': 'x'}, {'report': 'out.fastq'}):
            with self.subTest(overrides=overrides), self.assertRaises(ValueError):
                run_tool.resolve(tool, defaults | overrides, check_files=False)

    def test_fastqc_boolean_flags_render_only_when_enabled(self):
        tool = run_tool.load_tool('fastqc')
        base = dict(reads=['a.fastq'], outdir='reports')
        argv = run_tool.arguments(tool, run_tool.resolve(tool, base | dict(max_length=200), check_files=False))
        self.assertEqual(argv[:3], ['fastqc', '--threads', '4'])
        self.assertEqual(argv[-3:], ['--outdir', 'reports', 'a.fastq'])
        self.assertEqual(argv[argv.index('--max_length') + 1], '200')
        for flag in ('--extract', '--delete', '--png', '--quiet', '--phred64', '--nogroup', '--fast5', '--debug', '--format', '--min_length', '--dup_length', '--contaminants', '--adapters', '--limits', '--dir', '--java'):
            self.assertNotIn(flag, argv)
        argv = run_tool.arguments(tool, run_tool.resolve(tool, base | dict(extract=True, delete=True, png=True, phred64=True, nogroup=True, quiet=True, fast5=True, debug=True, threads=8, memory=1024, format='bam', min_length=20, max_length=200, dup_length=50, contaminants='cont.txt', adapters='ad.txt', limits='lim.txt', tmpdir='tmp', java='/opt/java/bin/java', fast5_dirs=['nanopore']), check_files=False))
        for flag in ('--extract', '--delete', '--png', '--quiet', '--phred64', '--nogroup', '--debug'):
            self.assertIn(flag, argv)
        for flag, value in {'--threads': '8', '--memory': '1024', '--format': 'bam', '--min_length': '20', '--max_length': '200', '--dup_length': '50', '--contaminants': 'cont.txt', '--adapters': 'ad.txt', '--limits': 'lim.txt', '--dir': 'tmp', '--java': '/opt/java/bin/java', '--fast5': 'true'}.items():
            self.assertEqual(argv[argv.index(flag) + 1], value)
        self.assertEqual(argv[-1], 'nanopore')

    def test_fastqc_boolean_assignments_are_strict(self):
        tool = run_tool.load_tool('fastqc')
        self.assertIs(run_tool.parse_assignments(['extract=true'], tool)['extract'], True)
        self.assertIs(run_tool.parse_assignments(['extract=false'], tool)['extract'], False)
        for bad in ('extract=1', 'extract=yes', 'extract='):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                run_tool.parse_assignments([bad], tool)
        with self.assertRaises(ValueError):
            run_tool.resolve(tool, dict(reads='a.fastq', outdir='reports', extract='true'), check_files=False)

    def test_dry_run_has_no_output_side_effects(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'input.fastq'
            source.write_text('@r\nACGT\n+\nIIII\n')
            command = [sys.executable, str(ROOT / 'scripts/run_tool.py'), 'cutadapt-single', '--dry-run', '--set', f'reads={source}', '--set', f'trimmed={root}/new/out.fastq', '--set', f'report={root}/new/report.txt']
            result = subprocess.run(command, text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertFalse((root / 'new').exists())

    def test_generated_fixtures_are_valid_and_pairs_match(self):
        with tempfile.TemporaryDirectory() as directory:
            names = make_demo_data.generate(directory, 5)
            records = {}
            for name in names:
                lines = (Path(directory) / name).read_text().splitlines()
                self.assertEqual(len(lines), 20)
                for start in range(0, len(lines), 4):
                    self.assertEqual(len(lines[start+1]), len(lines[start+3]))
                records[name] = lines[::4]
            self.assertEqual([v[:-2] for v in records['metagen_R1.fastq']], [v[:-2] for v in records['metagen_R2.fastq']])
            with self.assertRaises(ValueError):
                make_demo_data.generate(directory, 5)

    def test_pipelines_have_resolvable_acyclic_graphs(self):
        for path in (ROOT / 'pipelines').glob('*.pipeline'):
            with self.subTest(path=path.name):
                validate_pipeline(json.loads(path.read_text()))


if __name__ == '__main__':
    unittest.main()
