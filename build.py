from pathlib import Path
import zipfile,hashlib,json,shutil
VERSION='2.9.0'
root=Path(__file__).resolve().parent
out=root.parent/f'outputs/Pribambase_Modern_{VERSION}';out.mkdir(exist_ok=True,parents=True)
vendor=root/'pribambase/vendor'
if not vendor.exists():
 for item in json.loads((root/'dependency-lock.json').read_text()):
  wheel=root/'build-wheels'/item['wheel']
  assert hashlib.sha256(wheel.read_bytes()).hexdigest()==item['sha256'], wheel
  with zipfile.ZipFile(wheel) as z:
   assert all(not Path(n).is_absolute() and '..' not in Path(n).parts for n in z.namelist())
   z.extractall(vendor)
DOCS=('README.md','README.zh-TW.md','CHANGELOG.md','使用說明.txt','功能說明.txt')
for folder in ('pribambase','client'):
 for name in DOCS:
  shutil.copy2(root/name,root/folder/name)
def write_file(z,path,name):
 info=zipfile.ZipInfo(str(name),(2026,11,16,0,0,0))
 info.compress_type=zipfile.ZIP_DEFLATED
 info.external_attr=0o100644<<16
 z.writestr(info,path.read_bytes(),compresslevel=9)
def archive(folder,target,prefix=''):
 with zipfile.ZipFile(target,'w',zipfile.ZIP_DEFLATED,compresslevel=9) as z:
  for path in sorted(folder.rglob('*')):
   rel=path.relative_to(folder)
   if path.is_file() and not path.name.startswith('._') and '__pycache__' not in rel.parts and path.suffix!='.pyc' and path.name not in {'.DS_Store','__pref.lua','__info.json'}:
    write_file(z,path,Path(prefix)/rel)
ase=out/f'Pribambase_Modern_{VERSION}_Aseprite.aseprite-extension'
archive(root/'client',ase)
shutil.copy2(ase,root/'pribambase/aseprite/pribambase_aseprite.aseprite-extension')
blender=out/f'Pribambase_Modern_{VERSION}_Blender_macOS_arm64.zip'
archive(root/'pribambase',blender,'pribambase')
source=out/f'Pribambase_Modern_{VERSION}_Source.zip'
with zipfile.ZipFile(source,'w',zipfile.ZIP_DEFLATED,compresslevel=9) as z:
 for folder in ('pribambase','client'):
  for p in sorted((root/folder).rglob('*')):
   rel=p.relative_to(root)
   if p.is_file() and not p.name.startswith('._') and not ({'vendor','__pycache__'} & set(rel.parts)) and (p.suffix in {'.py','.lua','.md','.txt','.json','.rgba','.bin'} or p.name in {'COPYING','LICENSE'}):
    write_file(z,p,Path('pribambase-modern')/rel)
 for name in ('build.py','LICENSE','dependency-lock.json')+DOCS:
  write_file(z,root/name,'pribambase-modern/'+name)
 for p in sorted((root/'build-wheels').glob('*.whl')):
  if not p.name.startswith('._'):
   write_file(z,p,'pribambase-modern/build-wheels/'+p.name)
 for p in sorted((root/'tests').glob('*')):
  if p.suffix in {'.py','.lua'} and not p.name.startswith('._'):
   write_file(z,p,'pribambase-modern/tests/'+p.name)
for name in DOCS+('dependency-lock.json',):
 shutil.copy2(root/name,out/name)
manifest={p.name:{'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'bytes':p.stat().st_size} for p in (ase,blender,source)}
(out/'SHA256.json').write_text(json.dumps(manifest,indent=2)+'\n')
for name,value in manifest.items():print(name,value['bytes'])
