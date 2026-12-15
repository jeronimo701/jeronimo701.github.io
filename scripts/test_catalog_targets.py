"""Regression checks for the published download targets in the generated catalogue."""
import json
import unittest
from pathlib import Path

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

    def test_firelamp_versions_are_not_mixed(self):
        card=self.cards['FireLamp-Portable']
        self.assertEqual(card['latest']['tag'],'v3.2.0-esp8266-cumulative.1')
        self.assertEqual(card['latestUrl'],card['latest']['url'])
        for key,tag in [('FireLamp-S2-381','s2mini-3.8.1-portable-1'),('FireLamp-S2-42','s2mini-4.2-portable-1'),('FireLamp-Android','android-v1.1.5')]:
            self.assertEqual(self.cards[key]['latest']['tag'],tag)
            self.assertEqual(self.cards[key]['latestUrl'],self.cards[key]['latest']['url'])

if __name__=='__main__': unittest.main()
