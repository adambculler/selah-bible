"""OpenBible links retain chapter and book boundaries; WLC/TR match by verse number only."""
from pathlib import Path
import sqlite3,json,functools
from engine import BOOKS,OSIS
ROOT=Path(__file__).resolve().parent/'studies'
DB=ROOT/'study.db'
BOOK=dict(zip(OSIS,BOOKS,strict=True))
def build():
    tmp=DB.with_suffix('.building');tmp.unlink(missing_ok=True);db=sqlite3.connect(tmp)
    db.execute('create table original(b,c,v,source,text,primary key(b,c,v)) without rowid')
    for ed in ['WLC','TR']:
        books=json.loads((ROOT/(ed+'.json')).read_text())['books']
        print(ed,len(books),[x['name'] for x in books if x['name'] not in BOOKS])
        for book in books:
            b=book['name'].replace('Song of Songs','Song of Solomon').replace('Revelation of John','Revelation')
            prefix,_,rest=b.partition(' ')
            if prefix in ('I','II','III'):b=f'{len(prefix)} {rest}'
            if b not in BOOKS:raise ValueError(b)
            rows=[(b,ch['chapter'],v['verse'],ed,v['text']) for ch in book['chapters'] for v in ch['verses'] if v['text'].strip()]
            db.executemany('insert into original values(?,?,?,?,?)',rows)
    db.execute('create table links(src,dest,votes)')
    with (ROOT/'cross_references.txt').open() as f:
        next(f);db.executemany('insert into links values(?,?,?)',((a,b,int(v)) for a,b,v in (line.strip().split('\t') for line in f if line.strip())))
    db.execute('create index byvote on links(src,votes desc)');db.commit()
    print(db.execute('select source,count(distinct b),count(*) from original group by source').fetchall(),db.execute('select count(*) from links').fetchone());db.close();tmp.replace(DB)
@functools.cache
def database():return sqlite3.connect(DB.as_uri()+'?mode=ro',uri=True)
def original(book,chapter,verse):
    if not DB.is_file():return ''
    hit=database().execute('select source,text from original where b=? and c=? and v=?',(book,chapter,verse)).fetchone()
    return (hit[0]+'  ·  Same verse number, not word alignment\n'+hit[1]) if hit else ''
def references(book,chapter,verse):
    if book not in BOOKS or not DB.is_file():return []
    src=f'{OSIS[BOOKS.index(book)]}.{chapter}.{verse}';results=[]
    for dest, in database().execute('select dest from links where src=? order by votes desc limit 32',(src,)):
        first,_,last=dest.partition('-');parts=first.split('.')
        if len(parts)==3 and parts[0] in BOOK:
            ref=f'{BOOK[parts[0]]} {parts[1]}:{parts[2]}'
            end=last.split('.')
            if last and last!=first:
                if len(end)!=3 or end[0] not in BOOK:continue
                prefix=BOOK[end[0]]+' ' if end[0]!=parts[0] else ''
                if parts[:2]!=end[:2]:prefix+=end[1]+':'
                ref+='–'+prefix+end[2]
            if ref not in results:results.append(ref)
    return results

def sections(bible,ed,ref):
    """Split an OpenBible span into navigable chapters, without guessing endpoints."""
    if ref.count(':')==1:return [ref] if bible.passage(ed,ref) else []
    first,sep,last=ref.partition('–');start=bible.resolve(ed,first)
    if not sep or not start:return []
    b,c,v=start
    end=bible.resolve(ed,last if ' ' in last else b+' '+last)
    if not end:return []
    eb,ec,ev=end;i,j=BOOKS.index(b),BOOKS.index(eb)
    if (i,c,v)>(j,ec,ev):return []
    result=[]
    for book in BOOKS[i:j+1]:
        for chapter in range(c if book==b else 1,(ec if book==eb else bible.chapters(ed,book))+1):
            verses=bible.chapter(ed,book,chapter)
            if not verses:return []
            low=v if (book,chapter)==(b,c) else verses[0][0]
            high=ev if (book,chapter)==(eb,ec) else verses[-1][0]
            result.append(f'{book} {chapter}:{low}'+(f'–{high}' if high!=low else ''))
    return result
if __name__=='__main__':build()
