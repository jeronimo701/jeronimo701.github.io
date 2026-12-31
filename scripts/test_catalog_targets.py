"""Regression checks for the published download targets in the generated catalogue."""
import json
import unittest
from pathlib import Path
from update_catalog import infer_platforms,select_release

class TargetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        data=json.loads((Path(__file__).resolve().parents[1]/'site/catalog.json').read_text(encoding='utf-8'))
        cls.cards={p['id']:p for p in data['projects']}

    def test_drive_has_both_prerelease_platforms(self):
        card=self.cards['Eva-to-Drive']
        self.assertIsNone(card['latest'])
        self.assertIsNotNone(card['preview'])
        self.assertEqual({c['platform'] for c in card['channels']},{'windows','android'})
        self.assertEqual(len({c['url'] for c in card['channels']}),2)

    def test_books_has_apk(self):
        card=self.cards['EvaBooksTransfer']
        self.assertEqual(card['title'],'Полка от Евы')
        self.assertIn('android',card['platforms'])
        release=card['latest'] or card['preview']
        self.assertTrue(any(a['name'].endswith('.apk') for a in release['assets']))

    def test_explicit_shelves_cover_new_projects(self):
        for key in ('Eva-to-Drive','EvaBooksTransfer','EvaFiles','EvaDocs'):
            self.assertIn('tools',self.cards[key]['shelves'])
        for key in ('Boris','GlowSyncNext','Ugol','beam-windows-tool','FireLamp-Portable','FireLamp-S2-381','FireLamp-S2-42','FireLamp-Android'):
            self.assertIn('home',self.cards[key]['shelves'])
        self.assertIn('notes',self.cards['EvaShadow2']['shelves'])
        for shelf in ('notes','maps','media','tools','home'):
            self.assertTrue(any(shelf in c.get('shelves',[]) for c in self.cards.values()))

    def test_firelamp_versions_are_not_mixed(self):
        card=self.cards['FireLamp-Portable']
        self.assertTrue(card['latest']['tag'].startswith('v3.2.0-esp8266-'))
        self.assertEqual(card['latestUrl'],card['latest']['url'])
        for key,tag in [('FireLamp-S2-381','s2mini-3.8.1-portable-1'),('FireLamp-S2-42','s2mini-4.2-portable-1')]:
            self.assertEqual(self.cards[key]['latest']['tag'],tag)
            self.assertEqual(self.cards[key]['latestUrl'],self.cards[key]['latest']['url'])
        android=self.cards['FireLamp-Android']
        self.assertTrue(android['latest']['tag'].startswith('android-v'))
        self.assertTrue(any(a['name'].endswith('.apk') for a in android['latest']['assets']))

    def test_shadow_stable_and_legacy_are_separate(self):
        current=self.cards['EvaShadow2'];legacy=self.cards['EvaShadow']
        self.assertTrue(current['latest']['tag'].startswith('v2.'))
        self.assertIsNone(current['preview'])
        self.assertEqual(legacy['latest']['tag'],'v0.3.15')
        self.assertLess(current['order'],legacy['order'])

    def test_translation_apps_share_notes_shelf_and_stable_apk(self):
        for key in ('LapkiEva','EvaTranslator','EvaBag'):
            card=self.cards[key]
            self.assertIn('notes',card['shelves'])
            self.assertIn('android',card['platforms'])
            self.assertIsNotNone(card['latest'])
            self.assertTrue(any(a['name'].endswith('.apk') for a in card['latest']['assets']))
        self.assertEqual(self.cards['EvaTranslator']['title'],'Лапки: Переводчик')
        self.assertLess(self.cards['LapkiEva']['order'],self.cards['EvaTranslator']['order'])
        self.assertLess(self.cards['EvaTranslator']['order'],self.cards['EvaBag']['order'])

    def test_new_android_apps_have_russian_names_and_filters(self):
        for key,title in [('Navi','Нави'),('ShadowDesk','Стол Тени'),('Televa','Телева')]:
            self.assertEqual(self.cards[key]['title'],title)
            self.assertIn('android',self.cards[key]['platforms'])
            self.assertTrue(self.cards[key]['shelves'])

class SelectionTests(unittest.TestCase):
    def test_future_android_release_is_selected_without_firmware_or_preview(self):
        def release(tag,date,preview=False,draft=False):return dict(tag_name=tag,published_at=date,prerelease=preview,draft=draft)
        rows=[release('android-v1.3','2027-01-01'),release('v3.2.0-esp8266-next','2027-01-05'),release('android-v1.4-beta','2027-01-07',True),release('android-v1.2','2026-12-01'),release('android-v1.5','2027-01-09',draft=True)]
        selected=select_release(rows,{'tagPattern':'^android-v'},lambda tag:self.fail('No fixed-tag lookup expected'))
        self.assertEqual(selected['tag_name'],'android-v1.3')
        self.assertIsNone(select_release(rows,{'tagPattern':'^unknown-'},lambda tag:None))

    def test_legacy_release_outside_first_page_is_looked_up_by_tag(self):
        old=dict(tag_name='v0.3.15',draft=False,prerelease=False)
        calls=[]
        def lookup(tag):calls.append(tag);return old
        self.assertEqual(select_release([],{'tag':'v0.3.15'},lookup),old)
        self.assertEqual(calls,['v0.3.15'])

    def test_new_apk_is_android_even_without_manual_override(self):
        rows=[dict(draft=False,assets=[dict(name='NewApp-1.0.apk'),dict(name='NewApp-1.0-sources.zip')])]
        self.assertEqual(infer_platforms({'topics':[],'description':''},rows),['android'])

if __name__=='__main__': unittest.main()
