import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from script.practice_review import make_review_app, student_key
from script.wiring_recorder import WiringRecorder


class PracticeReviewTests(unittest.TestCase):
    def test_previous_and_new_practices_and_exam_isolation(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            store = WiringRecorder(root / 'history.sqlite3')
            meta = dict(student_no='01', student_name='同名学生', rule_filename='A/B.json')
            def finish(metadata):
                rid = store.begin(metadata, [])
                store.append_snapshot(rid, [['L1', 'QS1-1']], 1)
                store.finish(rid)
                return rid

            old = finish(meta)
            exam = finish(dict(meta, test_id='17'))
            store.practice_root = root / '练习回顾'
            other = finish(dict(meta, student_no='02'))
            self.assertEqual(len(list(store.practice_root.glob('*/*.json'))), 1)
            web = make_review_app(lambda: store).test_client()
            def get(path):
                return web.get(path, base_url='http://127.0.0.1')
            self.assertEqual(get('/').text.count('同名学生'), 2)
            files = list(store.practice_root.glob('*/*.json'))
            self.assertEqual({json.loads(p.read_text('utf-8'))['recording_id'] for p in files}, {old, other})
            self.assertIn(old, get('/students/' + student_key(meta)).text)
            self.assertNotIn(other, get('/students/' + student_key(meta)).text)
            self.assertEqual(get('/play/' + exam).status_code, 404)
            self.assertIn('三维接线端子板', get('/play/' + old).text)
