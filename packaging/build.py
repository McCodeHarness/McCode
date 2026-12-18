"""Build a per-user MSI and portable zip from a fresh staging tree using Python 3.12 x64."""
from pathlib import Path
import msilib as m, msilib.schema as schema, msilib.sequence as sequence
import hashlib, sys, zipfile, re
root, out = map(lambda p: Path(p).resolve(), sys.argv[1:])
out.mkdir(exist_ok=True)
base = "McCode-1.0.2-windows-x64"
msi = out / (base + ".msi")
portable = out / (base + "-portable.zip")
files = []
for path in sorted(root.rglob("*")):
    if not path.is_file():
        continue
    rel = path.relative_to(root)
    if rel.parts[0] in {"data", "backup", "tests", ".git", "packaging", ".env.local"} or rel.name in {"package-check.txt", ".gitignore"}:
        continue
    if "__pycache__" in rel.parts or rel.suffix in {".pyc", ".log", ".dpapi", ".env"}:
        continue
    if rel.parts[:4] == (".venv","Lib","site-packages","bin") and rel.name not in {"uv.exe","uvx.exe","uvw.exe"}:
        continue
    if rel.suffix.lower() in {".pdb",".chm"}:
        continue
    files.append(rel)
assert len(files)<32000 and Path("McCode.exe") in files
db=m.init_database(str(msi),schema,"McCode²",m.gen_uuid(),"1.0.2","McCodeHarness")
def add(table,*rows):
    m.add_data(db,table,rows)
summary=db.GetSummaryInformation(5)
summary.SetProperty(m.PID_WORDCOUNT,10)
summary.SetProperty(m.PID_PAGECOUNT,500)
summary.Persist()
add("Property",("ARPNOMODIFY","1"),("ARPCOMMENTS","Local Windows coding workspace"),("ARPOPTIONAL", "1"))
for table in ("InstallExecuteSequence","InstallUISequence","AdminExecuteSequence","AdminUISequence","AdvtExecuteSequence"):
    rows=[r for r in getattr(sequence,table) if r[2]>0]
    if rows:add(table,*rows)
add("Directory",("TARGETDIR",None,"SourceDir"),("LocalAppDataFolder","TARGETDIR","."),("ProgramMenuFolder","TARGETDIR","."),("INSTALLDIR","LocalAppDataFolder","MCCODE2|McCodeHarness"))
add("Feature",("Core",None,"McCode","Desktop and local runtime",1,1,"INSTALLDIR",0))
dirs={Path("."):"INSTALLDIR"}
components={}
cab=[]
for n,rel in enumerate(files,1):
    for folder in reversed(rel.parents):
        if folder not in dirs:
            idx=len(dirs)
            dirs[folder]="D%d"%idx
            add("Directory",(dirs[folder],dirs[folder.parent],"Q%07d|%s"%(idx,folder.name)))
    key="F%d"%n
    if rel.parent not in components:
        comp=components[rel.parent]="C%d"%n
        add("Component",(comp,m.gen_uuid(),dirs[rel.parent],256,None,key))
        add("FeatureComponents",("Core",comp))
    comp=components[rel.parent]
    if rel.name=="McCode.exe" and rel.parent==Path("."):
        add("Shortcut",("McCodeStart","ProgramMenuFolder","McCode2|McCode²",comp,"[#"+key+"]",None,"McCode coding workspace",None,None,None,1,"INSTALLDIR"))
    src=root/rel
    add("File",(key,comp,"M%07d|%s"%(n,rel.name),src.stat().st_size,None,None,512,n))
    cab.append((str(src),key))
print("Building",len(files),"files",flush=True)
cabpath=out/"runtime.cab"
m.FCICreate(str(cabpath),cab)
add("Media",(1,len(cab),None,"#runtime.cab",None,None))
m.add_stream(db,"runtime.cab",str(cabpath))
db.Commit()
del summary,db
with zipfile.ZipFile(portable,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=5) as z:
    for rel in files:z.write(root/rel,Path("McCode")/rel)
with (out/"SHA256SUMS.txt").open("w",encoding="ascii") as f:
    for path in (msi,portable):
        with path.open("rb") as src:print(hashlib.file_digest(src,"sha256").hexdigest(),path.name,file=f)
print("Complete",flush=True)
