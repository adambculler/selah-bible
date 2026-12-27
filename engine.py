"""Read-only Scripture store. Build separately with python3 engine.py."""
import re,sqlite3,zipfile
from pathlib import Path
from functools import lru_cache
ROOT=Path(__file__).resolve().parent/'data'
DB=ROOT/'scripture.db'
SOURCES={'BSB':'engbsb','BBE':'engBBE','WEB':'eng-web','KJV':'eng-kjv'}
CODES='GEN EXO LEV NUM DEU JOS JDG RUT 1SA 2SA 1KI 2KI 1CH 2CH EZR NEH EST JOB PSA PRO ECC SOL ISA JER LAM EZE DAN HOS JOE AMO OBA JON MIC NAH HAB ZEP HAG ZEC MAL MAT MAR LUK JOH ACT ROM 1CO 2CO GAL EPH PHI COL 1TH 2TH 1TI 2TI TIT PHM HEB JAM 1PE 2PE 1JO 2JO 3JO JUD REV'.split()
BOOKS='Genesis|Exodus|Leviticus|Numbers|Deuteronomy|Joshua|Judges|Ruth|1 Samuel|2 Samuel|1 Kings|2 Kings|1 Chronicles|2 Chronicles|Ezra|Nehemiah|Esther|Job|Psalms|Proverbs|Ecclesiastes|Song of Solomon|Isaiah|Jeremiah|Lamentations|Ezekiel|Daniel|Hosea|Joel|Amos|Obadiah|Jonah|Micah|Nahum|Habakkuk|Zephaniah|Haggai|Zechariah|Malachi|Matthew|Mark|Luke|John|Acts|Romans|1 Corinthians|2 Corinthians|Galatians|Ephesians|Philippians|Colossians|1 Thessalonians|2 Thessalonians|1 Timothy|2 Timothy|Titus|Philemon|Hebrews|James|1 Peter|2 Peter|1 John|2 John|3 John|Jude|Revelation'.split('|')
OSIS='Gen Exod Lev Num Deut Josh Judg Ruth 1Sam 2Sam 1Kgs 2Kgs 1Chr 2Chr Ezra Neh Esth Job Ps Prov Eccl Song Isa Jer Lam Ezek Dan Hos Joel Amos Obad Jonah Mic Nah Hab Zeph Hag Zech Mal Matt Mark Luke John Acts Rom 1Cor 2Cor Gal Eph Phil Col 1Thess 2Thess 1Tim 2Tim Titus Phlm Heb Jas 1Pet 2Pet 1John 2John 3John Jude Rev'.split()
NAMES=dict(zip(CODES,BOOKS,strict=True))
ALIASES={key.lower().replace(' ',''):b for codes in (BOOKS,CODES,OSIS) for key,b in zip(codes,BOOKS,strict=True)}
ALIASES.update(jn='John',psalm='Psalms',mt='Matthew',mk='Mark',lk='Luke',songofsongs='Song of Solomon')

def source(name):
    with zipfile.ZipFile(ROOT/(name+'_vpl.zip')) as z:
        for raw in z.read(name+'_vpl.txt').decode('utf-8-sig').splitlines():
            if not raw.strip():continue
            code,pos,text=raw.split(' ',2)
            if code not in NAMES:continue
            c,v=map(int,pos.split(':'))
            yield NAMES[code],c,v,text

def build():
    import hashlib,json
    tmp=DB.with_suffix('.building');tmp.unlink(missing_ok=True)
    db=sqlite3.connect(tmp)
    db.execute('CREATE TABLE verses(ed,book,c,v,body,unique(ed,book,c,v))')
    db.execute('CREATE TABLE provenance(ed,source,sha256,gaps)')
    for ed,name in SOURCES.items():
        all_rows=list(source(name))
        # Some VPL sources mark omitted duplicate verses as '[]' (BBE) or a
        # bare reference with no text (WEB). Keep them out of the index and
        # record them in provenance, as packs.py does for blank entries.
        rows=[];gaps=[]
        for book,c,v,text in all_rows:
            if not text.strip() or text.strip()=='[]':gaps.append(f'{book} {c}:{v}')
            else:rows.append((book,c,v,text))
        db.executemany('insert into verses values(?,?,?,?,?)',((ed,*r) for r in rows))
        db.execute('insert into provenance values(?,?,?,?)',(ed,name+'_vpl.zip',hashlib.sha256((ROOT/(name+'_vpl.zip')).read_bytes()).hexdigest(),json.dumps(gaps)))
        chapters={(b,c) for b,c,v,s in rows};missing=set(BOOKS)-{b for b,c in chapters}
        print(ed,len(rows),len(chapters),'missing books',missing,'absent first verses',len(chapters-{(b,c) for b,c,v,s in rows if v==1}),'blank/placeholder verses not indexed:',gaps,flush=True)
        if missing or len(chapters)!=1189:raise ValueError('Check chapter inventory')
        db.execute(f"CREATE VIRTUAL TABLE f{ed} USING fts5(body,content='')")
        db.execute(f'insert into f{ed}(rowid,body) select rowid,body from verses where ed=?',(ed,))
        db.execute(f"insert into f{ed}(f{ed}) values('optimize')")
        if db.execute('select book,c,v,body from verses where ed=? order by rowid',(ed,)).fetchall()!=rows:raise ValueError('Roundtrip mismatch')
    db.commit();print(db.execute('pragma integrity_check').fetchone());db.close();tmp.replace(DB)

class Bible:
    editions=list(SOURCES)
    def __init__(self):
        from packs import BASE,NAMES as optional,local_dir,PIN
        self.db=sqlite3.connect(DB.as_uri()+'?mode=ro',uri=True)
        self.editions=list(SOURCES);self.gaps={};self.failed=[]
        import json
        try:
            for ed,gaps in self.db.execute('select ed,gaps from provenance'):
                self.gaps[ed]=json.loads(gaps)
        except sqlite3.Error:
            pass
        for ed in optional:
            file=BASE/(ed+'.db')
            if not file.is_file():file=local_dir()/file.name
            if not file.is_file() or file.is_symlink():continue
            try:
                self.db.execute(f'attach database ? as p{ed}',(file.as_uri()+'?mode=ro',))
                name,gaps,digest=self.db.execute(f'select name,gaps,sha256 from p{ed}.provenance').fetchone()
                if name!=optional[ed] or digest!=PIN[ed]:raise ValueError('Wrong edition')
                self.db.execute(f'select body from p{ed}.verses limit 1').fetchone()
                self.db.execute(f'select rowid from p{ed}.f{ed} limit 1').fetchone()
                self.gaps[ed]=json.loads(gaps);self.editions.append(ed)
            except (sqlite3.Error,ValueError,TypeError):self.failed.append(ed)
    def table(self,ed):
        if ed not in self.editions:raise ValueError('Uninstalled edition')
        return 'main.verses' if ed in SOURCES else f'p{ed}.verses'
    def books(self,ed):return BOOKS
    @lru_cache(maxsize=300)
    def chapters(self,ed,b):return self.db.execute(f'select max(c) from {self.table(ed)} where ed=? and book=?',(ed,b)).fetchone()[0] or 0
    @lru_cache(maxsize=24)
    def chapter(self,ed,b,c):return self.db.execute(f'select v,body from {self.table(ed)} where ed=? and book=? and c=? order by v',(ed,b,c)).fetchall()
    def resolve(self,ed,q):
        m=re.fullmatch(r'([1-3]?\s*[a-zA-Z ]+?)\s*(\d{1,3})(?:[:.](\d{1,3}))?',q.strip())
        if not m:return None
        b=ALIASES.get(m[1].lower().replace(' ',''));c=int(m[2]);v=int(m[3] or 1)
        if b and any(n==v for n,_ in self.chapter(ed,b,c)):return b,c,v
    def passage(self,ed,q):
        if len(q)>120:return None
        parts=re.split(r'\s*[-–—]\s*',q.strip())
        if len(parts)>2:return None
        dest=self.resolve(ed,parts[0])
        if not dest:return None
        b,c,v=dest
        if len(parts)==1:return b,c,v,v
        if ':' not in parts[0] or not re.fullmatch('[0-9]{1,3}',parts[1]):return None
        end=int(parts[1])
        if end>=v and end in dict(self.chapter(ed,b,c)):return b,c,v,end
    def search(self,ed,q,limit=40):return self.results(ed,q,limit)[1]
    def results(self,ed,q,limit=24,offset=0):
        if len(q)>200:return 'Shorten your search',[],False
        tokens=re.findall(r'[^\W_]+',q)
        if len(tokens)>16:return 'Shorten your search',[],False
        if ed not in self.editions or not tokens:return 'No matches',[],False
        if re.match(r'^[1-3]?\s*[a-zA-Z ]+\s*\d',q) and not self.passage(ed,q):return 'Check the reference',[],False
        phrase='"'+' '.join(tokens)+'"';mode='Phrase'
        sql=f'select book,c,v,verses.body from f{ed} join {self.table(ed)} as verses on verses.rowid=f{ed}.rowid where f{ed} match ? limit ? offset ?'
        hits=self.db.execute(sql,(phrase,limit+1,offset)).fetchall()
        if not hits and len(tokens)>1 and not q.strip().startswith('"'):
            if not offset or not self.db.execute(sql,(phrase,1,0)).fetchone():
                mode='All words';hits=self.db.execute(sql,(' AND '.join('"'+x+'"' for x in tokens),limit+1,offset)).fetchall()
        ranked=sorted(hits[:limit],key=lambda r:(not r[3].lower().startswith(tokens[0].lower()),len(r[3])))
        return mode,ranked,len(hits)>limit

if __name__=='__main__':build()
