import pytest
from mccode import device_links as links, windows_tools, tool_directory
from pathlib import Path

def test_pair_code_never_in_args(monkeypatch):
    calls=[]
    def run(args,stdin=None,**kw):
        calls.append((args,stdin))
        return ['Successfully paired','connected','device','Success','versionCode=8'][len(calls)-1]
    monkeypatch.setattr(links,'_run',run)
    monkeypatch.setattr(links,'apk',lambda:Path('test.apk'))
    monkeypatch.setattr(windows_tools,'ensure',lambda name:name)
    assert 'verified' in links.adb_install('127.0.0.1:3210','127.0.0.1:4321','123456')
    assert calls[0][1]=='123456\n'
    assert all('123456' not in str(args) for args,_ in calls)
    assert calls[-2][0][1:5]==['-s','127.0.0.1:3210','install','-r']

@pytest.mark.parametrize('address',['-a:123','foo:0','host','host:99999','a b:12'])
def test_bad_address(address):
    with pytest.raises(ValueError):links._endpoint(address)

def test_guide_directory():
    menu=tool_directory.Directory([],{},'')
    for name in ('desktop_features','workbench','innovations'):
        assert menu.select(name)['instructions']
    rows=[p for p in tool_directory.GUIDES.iterdir() if p.name.startswith(('wb_','hub_'))]
    assert len(rows)==30
    assert sum(menu.select(p.name)['instructions'].count('## ') for p in rows)==200
    assert 'error' in tool_directory.Directory([],{},'',restricted=True).select('workbench')

