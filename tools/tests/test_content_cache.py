"""Validate content projection/checksums in Python; never execute game Lua."""
import copy
import hashlib
import json
import shutil
import subprocess
from pathlib import Path
import tempfile
import unittest

from tools import generate_content_cache as generator

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / 'Source'
CACHE = SOURCE / 'data/contentCache'


class ContentCacheTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = generator.build()
        cls.pins = json.loads(generator.PINS.read_bytes())

    def decode(self, index, record, field):
        return {key: json.loads(self.files['chunks-v2/' + digest[:2] + '/' + digest + '.json'])
                for key, digest in index['records'][record][field].items()}

    def test_exact_generated_file_set_and_chunk_checksums(self):
        actual = {str(p.relative_to(CACHE)): p.read_bytes() for p in CACHE.rglob('*.json')}
        self.assertEqual(actual, self.files)
        digests = set()
        for name, raw in self.files.items():
            if name.startswith('chunks-v2/'):
                digest = hashlib.sha256(raw).hexdigest()
                self.assertEqual(name, f'chunks-v2/{digest[:2]}/{digest}.json')
                self.assertNotIn(digest, digests)
                digests.add(digest)
        referenced = set()
        for name, raw in self.files.items():
            if name == 'base.json' or (name.startswith('package-') and name.count('-') == 1):
                for fields in json.loads(raw).get('records', {}).values():
                    for values in fields.values():
                        referenced.update(values.values())
        self.assertEqual(digests, referenced)

    def test_check_rejects_flat_duplicates_without_repairing_them(self):
        with tempfile.TemporaryDirectory() as temporary:
            destination = Path(temporary) / 'cache'
            shutil.copytree(CACHE, destination)
            chunk = next((destination / 'chunks-v2').glob('*/*.json'))
            legacy = destination / 'chunks-v2' / chunk.name
            legacy.write_bytes(chunk.read_bytes())
            result = subprocess.run([
                'python3', str(ROOT / 'tools/generate_content_cache.py'),
                '--check', '--output-dir', str(destination)], capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('generated content cache differs', result.stderr)
            self.assertEqual(legacy.read_bytes(), chunk.read_bytes())
            result = subprocess.run([
                'python3', str(ROOT / 'tools/generate_content_cache.py'),
                '--output-dir', str(destination)], capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('generation requires a fresh output directory', result.stderr)
            self.assertTrue(legacy.is_file())

    def test_every_package_field_round_trips_without_metadata_or_art_loss(self):
        catalog = json.loads(self.files['catalog.json'])
        self.assertEqual(set(catalog['packages']), set(self.pins['packages']))
        for root, name in catalog['packages'].items():
            index = json.loads(self.files[name + '.json'])
            exclusions = self.pins.get('package_exclusions', {}).get(root, {})
            excluded = set(exclusions.get('maps', []))
            sources = set(exclusions.get('text_sources', []))
            omitted = set(exclusions.get('ids', []))
            if root == 'data/zRemainder/':
                self.assertEqual(omitted, {
                    'pokered:OAKS_LAB:objects:1',
                    'pokered:OAKS_LAB:objects:8',
                    'pokered:BLUES_HOUSE:objects:2',
                })
            else:
                self.assertEqual(omitted, set())

            def scoped(record, field, values):
                if record in {'events', 'trainers'} and field != 'rival_classes':
                    return {key: value for key, value in values.items()
                            if key not in omitted and ':'.join(key.split(':')[:2]) not in excluded}
                if record == 'dialogue':
                    return {key: value for key, value in values.items()
                            if value.get('source') not in sources}
                return values

            for record, fields in index['records'].items():
                original = json.loads((SOURCE / root / (record + '.json')).read_bytes())
                for field in fields:
                    expected = scoped(record, field, original[field])
                    self.assertEqual(self.decode(index, record, field), expected, (root, record, field))
            events = json.loads((SOURCE / root / 'events.json').read_bytes())
            trainers = json.loads((SOURCE / root / 'trainers.json').read_bytes())['trainers']
            events = {field: scoped('events', field, events[field]) for field in ('events', 'signs')}
            trainers = scoped('trainers', 'trainers', trainers)
            expected = {key for key, event in events['events'].items() if event['kind'] == 'trainer'}
            self.assertEqual(set(index['ordinary_trainers']), expected)
            self.assertLessEqual(expected, trainers.keys())
            for field in ['events', 'signs']:
                self.assertEqual(index['items'][field], sorted(generator.item_ids(events[field])))
            self.assertEqual(index['trainer_flags'], {key: value['source_flag'] for key, value in trainers.items()
                                                     if value.get('source_flag')})

    def test_base_events_and_normalized_pewter_trainers_are_exact(self):
        index = json.loads(self.files['base.json'])
        original = json.loads((SOURCE / 'data/sourceEvents.json').read_bytes())['events']
        self.assertEqual(self.decode(index, 'events', 'events'), original)
        self.assertEqual(index['items']['events'], sorted(generator.item_ids(original)))
        meta = json.loads((SOURCE / 'data/pewterSlice/trainerNames.json').read_bytes())
        original = json.loads((SOURCE / 'data/pewterSlice/trainers.json').read_bytes())['trainers']
        expected = {d['id']: dict(d, name=meta['names'][d['class_source']], sprite_source=meta['sprites'][d['id']])
                    for d in original}
        self.assertEqual(self.decode(index, 'trainers', 'trainers'), expected)

    def test_pins_preserve_accepted_inputs_and_install_exact_checkpoint_c(self):
        from tools.generate_overworld_sprites import same_except_opaque_white
        for path, digest in self.pins['inputs'].items():
            revision = '2dd9f3cc' if path.startswith(('data/midgameEast/', 'data/midgameSouth/')) else 'd858032'
            if path.startswith('data/midgameSaffron/'):
                revision = '24ea539cd68142af6b50ca57841cdb8ae350f519'
            if path.startswith('data/zRemainder/'):
                revision = '68ff3b1f'
            if path == 'data/zCoast/dialogue.json':
                revision = 'e108bc2b8d645ffe97bf50e59f7acf7d87ac5743'
            elif path.startswith('data/zCoast/'):
                revision = 'b086c523fb0e7ab6193a7de6cff67f65674317cd'
            baseline = subprocess.check_output(['git', 'show', revision + ':Source/' + path])
            if path.endswith('/sprites.json'):
                current = (SOURCE / path).read_bytes()
                self.assertEqual(hashlib.sha256(current).hexdigest(), digest, path)
                # The remap rewrites current "w" back to historical "1". A baseline
                # that already uses "w" fails that rewrite even when the bytes match.
                self.assertTrue(current == baseline or same_except_opaque_white(current, baseline), path)
            else:
                self.assertEqual(hashlib.sha256(baseline).hexdigest(), digest, path)
        manifest = SOURCE / 'data/sourceMaps.json'
        from tools.activate_remainder import manifest as expected
        self.assertEqual(json.loads(manifest.read_bytes()), expected())
        self.assertEqual(len(expected()['maps']), 222)

    def test_registered_package_event_and_trainer_membership_stays_disjoint(self):
        base = json.loads(self.files['base.json'])
        events = set(base['records']['events']['events'])
        trainers = set(base['records']['trainers']['trainers'])
        catalog = json.loads(self.files['catalog.json'])
        for root, name in catalog['packages'].items():
            index = json.loads(self.files[name + '.json'])
            for field in ['events', 'signs']:
                current = set(index['records']['events'][field])
                self.assertFalse(events & current)
                events.update(current)
            current = set(index['records']['trainers']['trainers'] if root == 'data/sourceSlice/'
                          else index['ordinary_trainers'])
            self.assertFalse(trainers & current)
            trainers.update(current)

    def test_shared_art_and_text_have_identical_canonical_checksums(self):
        catalog = json.loads(self.files['catalog.json'])
        seen = {}
        for name in catalog['packages'].values():
            data = json.loads(self.files[name + '.json'])
            for record, field in [('dialogue', 'texts'), ('sprites', 'sprites')]:
                for key, digest in data['records'][record][field].items():
                    identity = (record, key)
                    if identity in seen:
                        self.assertEqual(seen[identity], digest, identity)
                    seen[identity] = digest

    def test_any_changed_pinned_input_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for path in self.pins['inputs']:
                target = root / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes((SOURCE / path).read_bytes())
            for path in self.pins['inputs']:
                target = root / path
                raw = target.read_bytes()
                target.write_bytes(raw + b' ')
                with self.subTest(path=path), self.assertRaisesRegex(ValueError, 'checksum differs'):
                    generator.build(root)
                target.write_bytes(raw)

    def test_future_package_is_data_driven_without_activating_existing_packages(self):
        # A future checkpoint supplies an explicitly pinned package. It needs no
        # Lua bootstrap edits to generate its index, and does not enter today's pins.
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            pins = copy.deepcopy(self.pins)
            for path in pins['inputs']:
                target = root / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes((SOURCE / path).read_bytes())
            new_root = 'data/checkpointFuture/'
            pins['packages'].append(new_root)
            for name in ['dialogue', 'sprites', 'events', 'trainers']:
                old = 'data/sourceSlice/' + name + '.json'
                new = new_root + name + '.json'
                target = root / new
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes((SOURCE / old).read_bytes())
                pins['inputs'][new] = pins['inputs'][old]
            pin_path = root / 'pins.json'
            pin_path.write_text(json.dumps(pins))
            files = generator.build(root, pin_path)
            catalog = json.loads(files['catalog.json'])
            self.assertIn(new_root, catalog['packages'])
            self.assertNotIn(new_root, self.pins['packages'])
            for name, raw in self.files.items():
                if name.startswith('chunks-v2/'):
                    self.assertEqual(files[name], raw)

    def test_conflicting_immutable_package_records_fail_even_with_updated_input_pin(self):
        for record, field in (('dialogue', 'texts'), ('sprites', 'sprites')):
            with self.subTest(record=record), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                source = root / 'Source'
                shutil.copytree(SOURCE, source)
                relative = 'data/midgameEast/' + record + '.json'
                path = source / relative
                data = json.loads(path.read_bytes())
                base = json.loads((source / ('data/sourceSlice/' + record + '.json')).read_bytes())
                shared = next(iter(data[field].keys() & base[field].keys()))
                data[field][shared]['source'] = 'fixture:conflicting-immutable-record'
                raw = generator.canonical(data)
                path.write_bytes(raw)
                pins = copy.deepcopy(self.pins)
                pins['inputs'][relative] = hashlib.sha256(raw).hexdigest()
                pinfile = root / 'pins.json'
                pinfile.write_bytes(generator.canonical(pins))
                with self.assertRaisesRegex(ValueError, 'conflicting immutable'):
                    generator.build(source, pinfile)

    def test_absent_id_list_matches_map_scoped_bytes(self):
        # No listed ids must not change canonical records. Catalog bytes follow
        # the pin file, so the comparison excludes that one hash carrier.
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / 'Source'
            shutil.copytree(SOURCE, source)
            bare = copy.deepcopy(self.pins)
            empty = copy.deepcopy(self.pins)
            for exclusions in bare.get('package_exclusions', {}).values():
                exclusions.pop('ids', None)
            for exclusions in empty.get('package_exclusions', {}).values():
                exclusions.pop('ids', None)
                exclusions['ids'] = []
            bare_path = root / 'bare.json'
            empty_path = root / 'empty.json'
            bare_path.write_bytes(generator.canonical(bare))
            empty_path.write_bytes(generator.canonical(empty))
            bare_files = generator.build(source, bare_path)
            empty_files = generator.build(source, empty_path)
            self.assertNotEqual(bare_files['catalog.json'], empty_files['catalog.json'])
            for name, raw in bare_files.items():
                if name != 'catalog.json':
                    self.assertEqual(empty_files[name], raw, name)

    def test_missing_exclusion_id_fails_and_a_listed_id_drops_from_every_field(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / 'Source'
            shutil.copytree(SOURCE, source)
            missing = copy.deepcopy(self.pins)
            missing['package_exclusions']['data/zRemainder/'].setdefault('ids', []).append(
                'pokered:NO_SUCH_MAP:objects:99')
            pinfile = root / 'missing.json'
            pinfile.write_bytes(generator.canonical(missing))
            with self.assertRaisesRegex(ValueError, 'excluded id missing from package'):
                generator.build(source, pinfile)
            # One id from each field the exclusion must cover: an event, a sign,
            # and a trainer. Each has to leave every index, not only its own.
            dropped = {
                'events': 'pokered:PEWTER_NIDORAN_HOUSE:objects:1',
                'signs': 'pokered:PALLET_TOWN:background_events:1',
                'trainers': 'pokered:OAKS_LAB:objects:1',
            }
            source_events = json.loads((source / 'data/zRemainder/events.json').read_bytes())
            source_trainers = json.loads((source / 'data/zRemainder/trainers.json').read_bytes())['trainers']
            self.assertIn(dropped['events'], source_events['events'])
            self.assertIn(dropped['signs'], source_events['signs'])
            self.assertIn(dropped['trainers'], source_trainers)
            present = copy.deepcopy(self.pins)
            present['package_exclusions']['data/zRemainder/']['ids'] = list(dropped.values())
            pinfile.write_bytes(generator.canonical(present))
            files = generator.build(source, pinfile)
            catalog = json.loads(files['catalog.json'])
            package = catalog['packages']['data/zRemainder/']
            indexes = {
                field: json.loads(files[f'{package}-{record}-{field}.json'])['records']
                for record, field in (('events', 'events'), ('events', 'signs'), ('trainers', 'trainers'))
            }
            for event_id in dropped.values():
                for records in indexes.values():
                    self.assertNotIn(event_id, records)
            self.assertIn('pokered:PEWTER_NIDORAN_HOUSE:objects:2', indexes['events'])
            self.assertIn('pokered:PALLET_TOWN:background_events:2', indexes['signs'])


if __name__ == '__main__':
    unittest.main()
