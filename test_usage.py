"""Cuenta del proveedor, privacidad y render de Herdr con fixtures sintéticos."""
import importlib.util
import json
import subprocess
import unittest
from unittest.mock import patch
from pathlib import Path

spec = importlib.util.spec_from_file_location('usage', Path(__file__).with_name('usage.py'))
assert spec is not None and spec.loader is not None
u = importlib.util.module_from_spec(spec)
spec.loader.exec_module(u)


class UsageTests(unittest.TestCase):
    def test_matching_account_is_unwrapped(self):
        raw = {'account':'alpha', 'available':True, 'usage':{'windows':[{'label':'Current week','used_percent':2}]}}
        with patch.object(u.subprocess,'run',return_value=subprocess.CompletedProcess([],0,json.dumps(raw))):
            result = u.fetch({'label':'Alpha','account':'alpha','command':['synthetic']})
        self.assertEqual(result['account'],'alpha')
        self.assertEqual(result['windows'][0]['used_percent'],2)

    def test_wrong_account_and_failed_command_are_not_free_quota(self):
        for code, data in ((0,{'account':'team','available':True}),(1,{'account':'alpha','available':True})):
            with patch.object(u.subprocess,'run',return_value=subprocess.CompletedProcess([],code,json.dumps(data))):
                result = u.fetch({'label':'Alpha','account':'alpha','command':['synthetic']})
            self.assertTrue(result['error'])
            self.assertFalse(result.get('windows'))

    def test_three_providers_render_without_clipping_at_popup_size(self):
        class Screen:
            text=[]
            def erase(self): pass
            def getmaxyx(self): return 24,104
            def addnstr(self,y,x,text,*args): self.text.append((y,text))
            def refresh(self): pass
        screen=Screen()
        providers=[{'label':label,'account':account,'active':account=='alpha','windows':[{'label':name,'used_percent':value} for name in ('Current session','Current week','Fable week')]} for label,account,value in [('Claude Alpha','alpha',0),('Claude Beta','team',94),('Codex',None,10)]]
        with patch.object(u.curses,'color_pair',return_value=0):
            u.draw(screen,{'primary':'alpha','delegate':'alpha','providers':providers},False)
        text=' '.join(t for _,t in screen.text)
        for expected in ('Claude Alpha','Claude Beta','Codex','[ACTIVA]','6% libre'):
            self.assertIn(expected,text)
        self.assertLess(max(y for y,_ in screen.text if y<22),22)


if __name__=='__main__':
    unittest.main()
