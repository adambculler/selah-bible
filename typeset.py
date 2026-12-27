"""BSB layout metadata only, derived from https://ebible.org/Scriptures/engbsb_usfm.zip.
Use scripture.db as sole text authority. Omit any break that fails exact reconciliation.
"""
from pathlib import Path
import re,sqlite3,zipfile,functools,sys
from engine import Bible,BOOKS,CODES
DB=Path(__file__).parent/'data'/'layout.db'

def clean(s):
    s=re.sub(r'\\[fx] .*?\\[fx]\*','',s)
    s=re.sub(r'\\w ([^|]+)\|[^\\]+\\w\*',r'\1',s)
    return ' '.join(s.split())

def build(archive):
    bible=Bible();tmp=DB.with_suffix('.stage');tmp.unlink(missing_ok=True)
    db=sqlite3.connect(tmp);db.execute('CREATE TABLE layout(b,c,v,title,formatted,primary key(b,c,v)) without rowid')
    codes=dict(zip(CODES,BOOKS));codes.update(dict(zip('SNG EZK JOL NAM MRK JHN PHP JAS 1JN 2JN 3JN'.split(),'Song of Solomon|Ezekiel|Joel|Nahum|Mark|John|Philippians|James|1 John|2 John|3 John'.split('|'),strict=True)))
    with zipfile.ZipFile(archive) as z:
        for filename in z.namelist():
            if not filename.endswith('.usfm'):continue
            b=codes[filename[3:6]];title='';c=0;v=None;parts=[];rows={}
            for line in z.read(filename).decode('utf-8-sig').splitlines():
                if line.startswith('\\c '):c=int(line.split()[1]);title='';v=None
                elif line.startswith('\\s1 '):title=clean(line[4:]);v=None
                elif line.startswith('\\v '):
                    m=re.match(r'\\v (\d+) (.*)',line)
                    if not m:v=None;continue
                    v=int(m[1]);parts=[clean(m[2])];rows[c,v]=(title,parts);title=''
                elif v and re.match(r'\\q[1234] ',line):
                    s=clean(line[4:])
                    if s:parts.append(('\u2003' if line[2]!='1' else '')+s)
            for (c,v),(title,parts) in rows.items():
                line=dict(bible.chapter('BSB',b,c)).get(v)
                if not line:continue
                formatted=''
                if len(parts)>1 and ' '.join(' '.join(parts).split())==' '.join(line.split()):formatted='\n'.join(parts)
                if '\\' in title:title=''
                if title or formatted:db.execute('insert into layout values(?,?,?,?,?)',(b,c,v,title,formatted))
    db.commit();print('headings, verse layouts',db.execute("select sum(title!=''),sum(formatted!='') from layout").fetchone());db.close();bible.db.close();tmp.replace(DB)

@functools.lru_cache(maxsize=32)
def formatting(ed,b,c):
    h={};lines={}
    if ed!='BSB' or not DB.is_file():return h,lines
    try:
        db=sqlite3.connect(DB.resolve().as_uri()+'?mode=ro',uri=True)
        try:
            for v,title,text in db.execute('select v,title,formatted from layout where b=? and c=?',(b,c)):
                if title:h[v]=title
                if text:lines[v]=text
        finally:db.close()
    except sqlite3.Error:return {},{}
    return h,lines
import hashlib,json
SPEECH=DB.with_name('speech.db')

def spans(raw,text):
    raw=re.sub(r'\\([fx]) .*?\\\1\*','',raw,flags=re.S)
    raw=re.sub(r'\\\+?w ([^|]+)\|[^\\]+\\\+?w\*',r'\1',raw)
    if '[' in text:
        # eBible KJV VPL brackets the supplied-word spans marked add in USFM.
        raw=re.sub(r'\\\+?add (.*?)\\\+?add\*',r'[\1]',raw,flags=re.S)
    raw=re.sub(r'\\\+?(?:add|nd|it|bd|sc)(?: |\*)','',raw)
    raw=re.sub(r'(?m)^\\(?:p|m|q[1-4]?|b|pi[1-3]?|nb)(?: |$)',' ',raw)
    mask=[];letters=[];on=False
    for part in re.split(r'(\\wj |\\wj\*)',raw):
        if part in ('\\wj ','\\wj*'):
            if on==(part=='\\wj '):return []
            on=not on;continue
        if '\\' in part:return []
        for char in part:
            if not char.isspace():letters.append(char);mask.append(on)
    if on or ''.join(letters)!=''.join(text.split()):return []
    ranges=[];i=0
    for pos,char in enumerate(text):
        if char.isspace():continue
        if mask[i]:
            if i and mask[i-1]:ranges[-1]=(ranges[-1][0],pos+1)
            else:ranges.append((pos,pos+1))
        i+=1
    return ranges

def build_speech(web,kjv):
    from packs import ALIASES
    books={ALIASES.get(code,code):book for code,book in zip(CODES,BOOKS)}
    bible=Bible();tmp=SPEECH.with_suffix('.building');tmp.unlink(missing_ok=True)
    db=sqlite3.connect(tmp);db.execute('create table marks(ed,b,c,v,digest,ranges,primary key(ed,b,c,v)) without rowid')
    for ed,archive in [('WEB',web),('KJV',kjv)]:
        matched=skipped=0
        with zipfile.ZipFile(archive) as z:
            for name in z.namelist():
                if not name.endswith('.usfm') or name[3:6] not in books:continue
                b=books[name[3:6]];raw=z.read(name).decode('utf-8-sig').replace('\r','')
                if '\\wj ' not in raw:continue
                chapters=re.split(r'(?m)^\\c (\d+) *$',raw)
                for num,chapter in zip(chapters[1::2],chapters[2::2]):
                    c=int(num);lines=dict(bible.chapter(ed,b,c));verses=re.split(r'(?m)^\\v (\d+) ',chapter)
                    for number,verse in zip(verses[1::2],verses[2::2]):
                        if '\\wj ' not in verse:continue
                        v=int(number);text=lines.get(v,'');indices=spans(verse,text)
                        if not indices:skipped+=1;continue
                        db.execute('insert into marks values(?,?,?,?,?,?)',(ed,b,c,v,hashlib.sha256(text.encode()).digest(),json.dumps(indices)));matched+=1
        print(ed,'matched',matched,'skipped',skipped)
        if matched<1000:raise ValueError('Insufficient verified markings')
    db.commit()
    if db.execute('pragma integrity_check').fetchone()!=('ok',):raise ValueError('Bad index')
    db.close();bible.db.close();tmp.replace(SPEECH)

def speech(ed,b,c,lines):
    if ed not in ('WEB','KJV') or not SPEECH.is_file():return {}
    try:
        db=sqlite3.connect(SPEECH.resolve().as_uri()+'?mode=ro',uri=True)
        try:
            found={}
            for v,digest,raw in db.execute('select v,digest,ranges from marks where ed=? and b=? and c=?',(ed,b,c)):
                text=lines.get(v,'')
                if hashlib.sha256(text.encode()).digest()!=digest:continue
                pairs=json.loads(raw)
                if all(type(i)==type(j)==int and 0<=i<j<=len(text) for i,j in pairs):found[v]=pairs
            return found
        finally:db.close()
    except (sqlite3.Error,ValueError,TypeError):return {}

if __name__=='__main__':
    if sys.argv[1]=='speech':build_speech(*sys.argv[2:])
    else:build(sys.argv[1])
