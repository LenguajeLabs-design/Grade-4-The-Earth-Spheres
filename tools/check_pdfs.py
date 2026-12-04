"""Verify page counts and complete bilingual content (requires pypdf)."""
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
        text = normalized(' '.join(page.extract_text() for page in pdf.pages))
        for page in pdf.pages:
            assert abs(float(page.mediabox.width)-595.276) < 1 and abs(float(page.mediabox.height)-841.89) < 1
        langs = ['en'] if edition['language'] == 'en' else ['en', edition['language']]
        expected = []
        for lang in langs:
            expected.extend(p[lang] for p in data['paragraphs'])
            for section in data['sections']:
                expected.extend(section.get('diagram', {}).get(lang, []))
            for word, meaning in data['words'][lang]:
                expected.extend([word, meaning])
            expected.extend(challenge[lang]['questions'])
            expected.append(challenge[lang]['frame'])
            expected.extend(p['title'] for p in source[lang]['pages'])
        for phrase in expected:
            assert normalized(phrase) in text, (path.name, 'missing content', phrase)
        count += 1
assert count == 48
print('48 PDFs checked: exact 1/2-page counts, A4 size, every passage, diagram key, vocabulary item, question and sentence frame preserved in both languages.')
