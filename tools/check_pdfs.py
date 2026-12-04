"""Verify fixed page counts, embedded visuals and full bilingual text (pypdf)."""
from pathlib import Path
import json
import re

from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = json.loads((ROOT/'assets'/'pdf'/'manifest.json').read_text())


def normalized(text):
    return re.sub(r'\s+', '', text)


count = 0
for key, record in MANIFEST['readers'].items():
    sphere, _, step = key.split('-')
    html = (ROOT/(sphere+('-step-2' if step == '2' else '')+'.html')).read_text()
    data = json.loads(re.search(r'<script id="reader-data" type="application/json">(.*?)</script>', html).group(1))
    source = json.loads((ROOT/'content'/f'{sphere}.json').read_text())
    challenge = json.loads((ROOT/'content'/'step2'/f'{sphere}.json').read_text()) if step == '2' else source
    for edition in record['files']:
        path = ROOT/'assets'/'pdf'/edition['path']
        pdf = PdfReader(path, strict=True)
        assert len(pdf.pages) == edition['pages'], (path.name, 'wrong page count')
        assert not pdf.is_encrypted
        images={}
        for page in pdf.pages:
            for obj in page['/Resources'].get('/XObject',{}).values():
                image=obj.get_object()
                if image.get('/Subtype')=='/Image':images[obj.idnum]=image
        assert len(images)==3,(path.name,'expected two scene illustrations and one connection diagram')
        assert all(int(image['/Width'])>=500 for image in images.values()),(path.name,'image resolution too low')
        text = normalized(' '.join(page.extract_text() for page in pdf.pages))
        for page in pdf.pages:
            assert abs(float(page.mediabox.width)-595.276) < 1 and abs(float(page.mediabox.height)-841.89) < 1
        langs = ['en'] if edition['language'] == 'en' else ['en', edition['language']]
        expected = []
        for lang in langs:
            expected.extend(p[lang] for p in data['paragraphs'])
            for section in data['sections']:
                expected.extend(section.get('diagram', {}).get(lang, []))
                keys=section.get('diagram', {}).get(lang, [])
                if keys:
                    diagram_pages=[]
                    for page in pdf.pages:
                        objects=page['/Resources'].get('/XObject',{}).values()
                        if any(obj.get_object().get('/Subtype')=='/Image' and int(obj.get_object()['/Width'])>900 for obj in objects):
                            diagram_pages.append(normalized(page.extract_text()))
                    assert len(diagram_pages)==1,(path.name,'missing diagram page')
                    assert all(normalized(key) in diagram_pages[0] for key in keys),(path.name,'diagram key is split over pages')
            for word, meaning in data['words'][lang]:
                expected.extend([word, meaning])
            expected.extend(challenge[lang]['questions'])
            expected.append(challenge[lang]['frame'])
            expected.extend(p['title'] for p in source[lang]['pages'])
            expected.extend(source[lang]['pages'][i]['caption'] for i in (0,2,5 if sphere=='atmosphere' else 4))
        for phrase in expected:
            assert normalized(phrase) in text, (path.name, 'missing content', phrase)
        count += 1
assert count == 40
print('40 PDFs checked: exact 2/3-page counts, three embedded site visuals each, A4 size, complete bilingual text and translated visual captions.')
