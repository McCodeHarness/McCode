"""Verify the launchpad recovers build-output selections to an editable source folder."""
from pathlib import Path
import sys
from playwright.sync_api import sync_playwright

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parents[1]
BUILD_PATH = r"C:\McCode-build-fast"
SOURCE_PATH = r"C:\McCode"
BUILD_ENTRIES = [
    {"name": "backup", "path": BUILD_PATH + r"\backup", "directory": True},
    {"name": "compile-cache", "path": BUILD_PATH + r"\compile-cache", "directory": True},
    {"name": "exe-release", "path": BUILD_PATH + r"\exe-release", "directory": True},
    {"name": "exe-stage", "path": BUILD_PATH + r"\exe-stage", "directory": True},
    {"name": "release", "path": BUILD_PATH + r"\release", "directory": True},
    {"name": "ai-coding-harness-addons.md", "path": BUILD_PATH + r"\ai-coding-harness-addons.md", "directory": False},
    {"name": "README.md", "path": BUILD_PATH + r"\README.md", "directory": False},
]
PARENT_ENTRIES = [{"name": "McCode", "path": SOURCE_PATH, "directory": True}]
SOURCE_ENTRIES = [
    {"name": "mccode", "path": SOURCE_PATH + r"\mccode", "directory": True},
    {"name": "web", "path": SOURCE_PATH + r"\web", "directory": True},
    {"name": "tests", "path": SOURCE_PATH + r"\tests", "directory": True},
    {"name": "pyproject.toml", "path": SOURCE_PATH + r"\pyproject.toml", "directory": False},
    {"name": "app_entry.py", "path": SOURCE_PATH + r"\app_entry.py", "directory": False},
]


def fixture_page(browser, workspace, build_entries, siblings, source_entries):
    page = browser.new_page(viewport={"width": 1280, "height": 850})
    page.on("pageerror", lambda error: print("page error:", error))
    page.route(
        "http://fixture.test/",
        lambda route: route.fulfill(
            content_type="text/html",
            body='''<section class="welcome"><div class="suggestions"></div></section>
              <div id="workspace">''' + workspace + '''</div>
              <select id="profile"><option value="local">Local model</option></select>
              <div id="conversation"></div><textarea id="prompt"></textarea>
              <div id="events"></div><span id="activityCount">0</span>
              <button id="newChat"></button><button id="runpodBtn"></button>''',
        ),
    )
    page.add_init_script(
        '''window.cfg={profiles:[{id:'local',provider:'local',name:'Local model'}],providers:[{id:'local'}]};
        window.busy=false;window.chatId=null;Object.defineProperty(window,'status',{value:()=>{},configurable:true});window.toast=(value)=>window.__toast=value;
        window.send=async()=>{(window.__sent ||= []).push(document.querySelector('#prompt').value)};
        window.loadChat=async()=>{};window.__config={workspace:''' + repr(workspace) + '''};
        window.__configWrites=0;window.__picker=0;window.__runpodStarts=0;window.__apiCalls=[];
        window.refreshConfig=async()=>{document.querySelector('#workspace').textContent=window.__config.workspace};'''
    )
    page.goto("http://fixture.test/")
    page.evaluate(
        """({buildPath,sourcePath,buildEntries,siblings,sourceEntries})=>{
          window.api=async(path,data)=>{
            window.__apiCalls.push({path,write:!!data});
            if(path.startsWith('/files?')){
              const target=new URLSearchParams(path.split('?')[1]).get('path');
              if(target===buildPath)return {path:buildPath,parent:'C:/',entries:buildEntries};
              if(target==='C:/')return {path:'C:/',parent:'C:/',entries:siblings};
              if(target===sourcePath)return {path:sourcePath,parent:'C:/',entries:sourceEntries};
              return {path:target,parent:'C:/',entries:[]};
            }
            if(path==='/chats')return [];
            if(path==='/config'&&data){window.__config=data;window.__configWrites++;return {saved:true};}
            if(path==='/config')return window.__config;
            if(path==='/runpod')window.__runpodStarts++;
            return {};
          };
          document.querySelector('#workspace').addEventListener('click',()=>window.__picker++);
        }""",
        {
            "buildPath": BUILD_PATH,
            "sourcePath": SOURCE_PATH,
            "buildEntries": build_entries,
            "siblings": siblings,
            "sourceEntries": source_entries,
        },
    )
    page.add_script_tag(path=str(ROOT / "web" / "launchpad.js"))
    return page


def main():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        page = fixture_page(browser, BUILD_PATH, BUILD_ENTRIES, PARENT_ENTRIES, SOURCE_ENTRIES)
        page.wait_for_function("document.querySelector('.launch-stack')?.textContent.includes('source project found')")
        assert page.locator(".launch-stack").inner_text() == "Build output folder · source project found: McCode"
        assert page.locator(".launch-source-switch").inner_text() == "Open McCode source ↗"
        assert page.locator(".launch-scan-start strong").inner_text() == "Switch to source project"
        assert "no scan or server start" in page.locator(".launch-scan-start small").inner_text()
        page.wait_for_function("!document.querySelector('.launch-scan-start').disabled")
        page.locator(".launch-scan-start").click()
        page.wait_for_function("document.querySelector('#workspace').textContent==='C:\\\\McCode'")
        page.wait_for_function("document.querySelector('.launch-scan-start strong')?.textContent==='Scan this project'")
        assert page.evaluate("window.__configWrites") == 1
        assert page.evaluate("window.__sent?.length||0") == 0
        assert page.evaluate("window.__runpodStarts") == 0
        assert page.evaluate("window.__picker") == 0
        print("Paired source recovery passed: source identified, explicit switch changes only workspace, no scan/run/Pod start.")
        browser.close()


if __name__ == "__main__":
    main()
