"""Check publishability, navigation and complete multilingual reading records."""
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit,unquote
import json
from hashlib import sha256

ROOT=Path(__file__).resolve().parents[1]
LANGS=('en','ja','ko','zh','de')
NARRATED_LANGS=('en','ja','ko','zh')

def translated_shape(source,translated,context):
    assert type(source) is type(translated),(context,'translation type mismatch')
    if isinstance(source,dict):
        assert source.keys()==translated.keys(),(context,'translation fields differ')
        for key,value in source.items():translated_shape(value,translated[key],context+'.'+key)
    elif isinstance(source,list):
        assert len(source)==len(translated),(context,'translation list length differs')
        for index,value in enumerate(source):translated_shape(value,translated[index],context+f'[{index}]')
    else:
        assert isinstance(translated,str) and translated.strip(),(context,'empty translation')

for sphere in ('biosphere','hydrosphere','geosphere','atmosphere'):
    content=json.loads((ROOT/'content'/f'{sphere}.json').read_text())
    translated_shape(content['en'],content['de'],sphere+'.de')
    challenge=json.loads((ROOT/'content'/'step2'/f'{sphere}.json').read_text())
    for lang in LANGS:
        translated_shape(challenge['en'],challenge[lang],sphere+'.step2.'+lang)
        assert len(challenge[lang]['pages'])==len(content[lang]['pages'])
        for base,extra in zip(content[lang]['pages'],challenge[lang]['pages']):
            assert len(base['body'])==len(extra['body'])
            assert all(a!=b for a,b in zip(base['body'],extra['body'])),(sphere,lang,'Step 2 repeats Step 1')

def extension_translations(record):
    if isinstance(record,dict):
        if 'en' in record:
            for lang in LANGS:translated_shape(record['en'],record[lang],'extension.'+lang)
        else:
            for value in record.values():extension_translations(value)
    elif isinstance(record,list):
        for value in record:extension_translations(value)
extension_translations(json.loads((ROOT/'content'/'earthquakes-volcanoes.json').read_text()))

class Page(HTMLParser):
    def __init__(self,path):
        super().__init__(convert_charrefs=True)
        self.path=path;self.ids=set();self.links=[];self.assets=[];self.script=False;self.json='';self.sections=0
        self.feed(path.read_text())
    def handle_starttag(self,tag,pairs):
        a=dict(pairs)
        if a.get('id'):
            assert a['id'] not in self.ids,(self.path.name,'duplicate id',a['id'])
            self.ids.add(a['id'])
        if tag=='a' and a.get('href'):self.links.append(a['href'])
        if tag in ('img','script') and a.get('src'):self.assets.append(a['src'])
        if tag=='link' and a.get('href'):self.assets.append(a['href'])
        if tag=='img':assert a.get('alt'),(self.path.name,'image has no alt text')
        if tag=='script' and a.get('id')=='reader-data':self.script=True
        if tag=='article' and 'book-page' in a.get('class',''):self.sections+=1
    def handle_endtag(self,tag):
        if tag=='script':self.script=False
    def handle_data(self,text):
        if self.script:self.json+=text

pages={p.name:Page(p) for p in ROOT.glob('*.html')}
for name,page in pages.items():
    for raw in page.assets+page.links:
        u=urlsplit(raw)
        if u.scheme or u.netloc:continue
        target=ROOT/unquote(u.path) if u.path else page.path
        assert target.exists(),(name,'missing local link',raw)
        if u.fragment and target.suffix=='.html':
            assert u.fragment in pages[target.name].ids,(name,'missing anchor',raw)
    if page.json:
        d=json.loads(page.json)
        assert '<option value="de">Deutsch · German</option>' in page.path.read_text(),(name,'German missing from selector')
        for key,record in d['localized'].items():
            assert all(isinstance(record.get(lang),str) and record[lang].strip() for lang in LANGS[1:]),(name,'missing localized translation',key)
    if name=='earthquakes-volcanoes.html':
        d=json.loads(page.json)
        assert d['audio'] is False and d['kind']=='extension'
        assert 'data-speak' not in page.path.read_text()
        assert len(d['paragraphs'])==9
        for record in d['paragraphs']:
            assert record['id'] in page.ids
            assert all(record.get(lang,'').strip() for lang in LANGS)
        assert 'earthquakes-volcanoes.html' in pages['geosphere.html'].links
        print(name,': nine translated paragraphs; reading-only extension and Geosphere link valid')
    elif name not in ('index.html','credits.html'):
        d=json.loads(page.json)
        step=d['step']
        assert step in (1,2)
        assert 'data-reading-step="1"' in page.path.read_text() and 'data-reading-step="2"' in page.path.read_text()
        sphere=name.removesuffix('.html').removesuffix('-step-2')
        source=json.loads((ROOT/'content'/f'{sphere}.json').read_text())
        passages=json.loads((ROOT/'content'/'step2'/f'{sphere}.json').read_text()) if step==2 else source
        for record in d['paragraphs']:
            parts=record['id'].split('-')
            index=int(parts[1])-1
            for lang in LANGS:
                expected=source[lang]['pages'][index]['callout'] if parts[2]=='callout' else passages[lang]['pages'][index]['body'][int(parts[3])-1]
                assert record[lang]==expected,(name,record['id'],lang,'published passage differs from source')
        assert page.sections==4,(name,'expected four reading sections')
        assert len(d['sections'])==4
        assert len(d['words']['en'])==5
        for p in d['paragraphs']:
            assert p['id'] in page.ids
            assert all(isinstance(p.get(lang),str) and p[lang].strip() for lang in LANGS),(name,'missing paragraph translation',p['id'])
        for s in d['sections']:
            assert s['id'] in page.ids
            assert all(s['title'].get(lang) for lang in LANGS)
            for key in ('diagram','extra'):
                if key in s:
                    for lang in LANGS:translated_shape(s[key]['en'],s[key][lang],name+'.'+key+'.'+lang)
        for lang in LANGS:translated_shape(d['words']['en'],d['words'][lang],name+'.words.'+lang)
        assert set(d.get('narration',{}))==(set(NARRATED_LANGS) if step==1 else set()),(name,'unexpected narration languages')
        for lang in NARRATED_LANGS if step==1 else ():
            clips=d['narration'][lang]
            spoken={p[lang] for p in d['paragraphs']}
            for s in d['sections']:
                spoken.add(s['title'][lang])
                spoken.update(s.get('diagram',{}).get(lang,[]))
                spoken.update(s.get('extra',{}).get(lang,[]))
            for pair in d['words'][lang]:
                spoken.update(('. '.join(pair),'。 '.join(pair)))
            assert spoken <= clips.keys(),(name,'missing narration',lang)
            for text,raw in clips.items():
                asset=ROOT/raw
                assert asset.exists() and asset.stat().st_size>4500,(name,'missing or empty audio',raw)
        print(name,': Step',step,'with four sections,',len(d['paragraphs']),'complete multilingual paragraphs; links and assets valid')
assert (ROOT/'.nojekyll').exists()
manifest=json.loads((ROOT/'assets'/'pdf'/'manifest.json').read_text())
assert manifest['version']==2
for sphere in ('biosphere','hydrosphere','geosphere','atmosphere'):
    for step in (1,2):
        key=f'{sphere}-step-{step}'
        record=manifest['readers'][key]
        source=(ROOT/'content'/f'{sphere}.json').read_bytes()
        if step==2:source+=(ROOT/'content'/'step2'/f'{sphere}.json').read_bytes()
        assert record['visuals']==[f'assets/images/{sphere}-{n}.webp' for n in (2,4,7 if sphere=='atmosphere' else 6)]
        for visual in record['visuals']:source+=(ROOT/visual).read_bytes()
        assert record['source_sha256']==sha256(source).hexdigest(),(key,'PDFs are stale; run tools/build_pdfs.py')
        assert {(f['language'],f['pages']) for f in record['files']}=={(lang,2 if lang=='en' and step==1 else 3) for lang in LANGS}
        page=pages[f'{sphere}'+('-step-2' if step==2 else '')+'.html']
        for f in record['files']:
            path=ROOT/'assets'/'pdf'/f['path']
            assert sha256(path.read_bytes()).hexdigest()==f['sha256'],(key,'PDF checksum differs',f['path'])
            assert 'assets/pdf/'+f['path'] in page.links,(key,'PDF missing from download panel',f['path'])
print('40 illustrated classroom PDFs are linked correctly and match the current text and image sources.')
print(len(pages),'HTML pages checked. GitHub Pages project-relative links are valid.')
print('German translations are complete across all readers, vocabulary and localized text.')
print('The original four narrated languages are preserved; German, Step 2 and the extension require no audio.')
