"""Build optional per-edition read-only resources from HelloAO simple JSON."""
from pathlib import Path
import json,sqlite3,sys,hashlib
from engine import BOOKS,CODES
BASE=Path(__file__).resolve().parent/'packs'
NAMES={'DBY':'Darby Translation','GNV':'Geneva Bible 1599','WBS':'Noah Webster Bible','YLT':"Young's Literal Translation",'ASV':'American Standard Version (1901)','MSB':'Majority Standard Bible'}
ALIASES=dict(zip('SOL EZE JOE NAH MAR JOH PHI JAM 1JO 2JO 3JO'.split(),'SNG EZK JOL NAM MRK JHN PHP JAS 1JN 2JN 3JN'.split(),strict=True))

PIN={
    'ASV':'0bab509965a794ad3b923f077ddcb7ae60c2f61a19e2c3adb72ec280ab901f27',
    'DBY':'c70d8c502f09b9f36dfa26a2139f0a61da5d9ee498c9a81e9afa2507a229d6d6',
    'GNV':'df13e9c7c2566fad609c71683850024303d465478333ec899fd3fbd021ccbc31',
    'MSB':'8884facaa1c7dd21414c6ad41c085eb415e368f9cb18f3b25269890dd88a50bd',
    'WBS':'d81aa04f301c550de34f14de2ac3177c03c05bc746f06cf86383d7b709e4fa36',
    'YLT':'14a68b616335075a1287294a76b898fe9b6021fd9eeec1b3c1931500c67410b1'}

def local_dir():
    import os
    root=Path(os.environ.get('XDG_DATA_HOME',''))
    if not root.is_absolute():root=Path.home()/'.local/share'
    return root/'selah'/'packs'

def add_local(path):
    import tempfile,os
    path=Path(path)
    if not path.is_file() or path.stat().st_size>16000000:raise ValueError('Expected a local edition JSON')
    raw=path.read_bytes();digest=hashlib.sha256(raw).hexdigest()
    ed=next((key for key,val in PIN.items() if val==digest),None)
    if not ed:raise ValueError('File does not match a verified edition')
    folder=local_dir();folder.mkdir(mode=0o700,parents=True,exist_ok=True)
    target=folder/(ed+'.db')
    if folder.is_symlink() or target.exists() or (BASE/target.name).exists():raise FileExistsError('Already installed or unsafe folder')
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        source=Path(temp)/'edition.json';source.write_bytes(raw);install(source,ed,Path(temp))
        os.link(Path(temp)/target.name,target)
    return target

def remove_local(ed):
    if ed not in PIN or local_dir().is_symlink():raise ValueError('Not a local pack')
    file=local_dir()/(ed+'.db')
    if file.is_symlink() or not file.is_file():raise ValueError('Not a local pack')
    db=sqlite3.connect(file.as_uri()+'?mode=ro',uri=True)
    try:
        if db.execute('select name,sha256 from provenance').fetchall()!=[(NAMES[ed],PIN[ed])]:raise ValueError('Unrecognized pack')
    finally:db.close()
    file.unlink()

def install(path,ed,folder=BASE):
    if ed not in NAMES or path.stat().st_size>16000000:raise ValueError('Unknown format')
    raw=path.read_bytes();src=json.loads(raw);meta=src['translation']
    if meta['name']!=NAMES[ed] or [x['id'] for x in src['books']]!=[ALIASES.get(x,x) for x in CODES]:raise ValueError('Unrecognized edition or book order')
    rows=[];missing=[]
    for b,book in zip(BOOKS,src['books'],strict=True):
        for num,entry in enumerate(book['chapters'],1):
            chapter=entry['chapter'];c=chapter['number']
            if c!=num:raise ValueError(b)
            for verse in chapter['content']:
                if verse['type']!='verse':continue
                v=verse['number'];text=verse['text']
                if not isinstance(text,str) or not isinstance(v,int):raise ValueError((b,c,v))
                if not text.strip():missing.append(f'{b} {c}:{v}');continue
                rows.append((ed,b,c,v,text))
    if len({(r[1],r[2]) for r in rows})!=1189 or len(rows)<30000:raise ValueError('Incomplete')
    folder.mkdir(exist_ok=True);target=folder/(ed+'.db');tmp=target.with_suffix('.building');tmp.unlink(missing_ok=True)
    db=sqlite3.connect(tmp)
    try:
        db.execute('create table verses(ed,book,c,v,body,unique(ed,book,c,v))');db.executemany('insert into verses values(?,?,?,?,?)',rows)
        db.execute(f"create virtual table f{ed} using fts5(body,content='')")
        db.execute(f'insert into f{ed}(rowid,body) select rowid,body from verses');db.execute(f"insert into f{ed}(f{ed}) values('optimize')")
        db.execute('create table provenance(name,url,license,sha256,gaps)');db.execute('insert into provenance values(?,?,?,?,?)',(meta['name'],f'https://bible.helloao.org/api/eng_{ed.lower()}/complete.simple.json',meta['licenseUrl'],hashlib.sha256(raw).hexdigest(),json.dumps(missing)))
        db.commit()
        if db.execute('select * from verses order by rowid').fetchall()!=rows or db.execute('pragma integrity_check').fetchone()!=('ok',):raise ValueError('Verification failed')
    finally:db.close()
    tmp.replace(target);print(ed,len(rows),'blank source entries not indexed:',missing,flush=True)
if __name__=='__main__':
    try:
        if sys.argv[1:2]==['add'] and len(sys.argv)==3:print('Installed',add_local(sys.argv[2]).stem)
        elif sys.argv[1:2]==['remove'] and len(sys.argv)==3:remove_local(sys.argv[2]);print('Removed',sys.argv[2])
        elif sys.argv[1:] and all(Path(f).suffix=='.json' for f in sys.argv[1:]):
            for f in sys.argv[1:]:install(Path(f),Path(f).stem.upper())
        else:raise ValueError('Use add FILE or remove CODE')
    except (OSError,sqlite3.Error,ValueError) as exc:raise SystemExit(str(exc))
