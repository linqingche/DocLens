from pathlib import Path
import hashlib,json,sys
lock=Path('models.lock.json')
def hashes():
 result={}
 for f in sorted(Path('models').glob('*/*')):
  if f.is_file() and not f.name.endswith('.part'):
   with f.open('rb') as h:result[f.as_posix()]=hashlib.file_digest(h,'sha256').hexdigest()
 return result
if __name__=='__main__':
 files=hashes()
 if '--record' in sys.argv and not lock.exists():lock.write_text(json.dumps(files,indent=1))
 expected=json.loads(lock.read_text())
 for f,h in expected.items():
  if files.get(f)!=h:raise SystemExit('Model file mismatch: '+f)
 print(len(expected),'files verified')
