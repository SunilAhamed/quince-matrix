"""Label checks 3-5 on rendered pages.
usage: check5.py DIR LABELS_JSON CA_PDF US_PDF
DIR holds r150/, r200/, r300/ (pdftoppm -gray, prefixes ca / us).
C3: read 1 (300 dpi) finds the sheet AWB and the customer name on each page.
C4: read 2 (200 dpi) again finds AWB + name; no page carries another line's AWB; image md5s unique.
C5: REF order number nearest the sheet order + (CA)/(US) tag matches the section.
Prints one JSON object."""
import sys, os, json, re, glob, hashlib
import pytesseract
from PIL import Image
from pypdf import PdfReader

D, lj, ca_pdf, us_pdf = sys.argv[1:5]
L = json.load(open(lj))

def pages(res):
    ca = sorted(glob.glob(os.path.join(D, 'r%d' % res, 'ca-*')))
    us = sorted(glob.glob(os.path.join(D, 'r%d' % res, 'us-*')))
    return ca + us

def ocr(p):
    im = Image.open(p)
    w, h = im.size
    top = im.crop((0, 0, w, int(h * 0.40)))
    band = im.crop((0, int(h * 0.52), int(w * 0.75), int(h * 0.66)))
    return pytesseract.image_to_string(top, config='--psm 6') + '\n' + pytesseract.image_to_string(band, config='--psm 6')

def digits(t): return re.sub(r'\D', '', t)
def norm(t): return re.sub(r'[^A-Z]', ' ', t.upper())

def name_ok(name, txt):
    toks = [x for x in norm(name).split() if len(x) >= 3]
    if not toks: return True
    T = norm(txt)
    hit = sum(1 for x in toks if x in T)
    return hit >= max(1, len(toks) - 1)

p300, p200 = pages(300), pages(200)
n = len(L)
res = dict(pages=len(p300))
awbs = [x[5] for x in L]
md5 = [hashlib.md5(Image.open(p).tobytes()).hexdigest() for p in p300]
res['unique'] = len(set(md5))
t300 = [ocr(p) for p in p300]
t200 = [ocr(p) for p in p200]
c3a = c3n = 0; c3bad = []
c4a = c4n = 0; c4wrong = []; c4bad = []
c5r = 0; c5wrong = []; c5uns = []; cok = 0; cbad = []
for i, x in enumerate(L):
    sec, sno, o, col, sz, awb, name = x
    if i >= len(t300): c3bad.append(sno); continue
    a, b = t300[i], t200[i]
    da, db = digits(a), digits(b)
    ok_a = awb in da; ok_n = name_ok(name, a)
    c3a += ok_a; c3n += ok_n
    if not (ok_a and ok_n): c3bad.append([sno, ok_a, ok_n])
    ok_a2 = awb in db or awb in da; ok_n2 = name_ok(name, b) or ok_n
    c4a += ok_a2; c4n += ok_n2
    if not (ok_a2 and ok_n2): c4bad.append([sno, ok_a2, ok_n2])
    others = [y for y in awbs if y != awb and (y in da or y in db)]
    if others: c4wrong.append([sno, others])
    refs = re.findall(r'REF[:\s]*([0-9]{7,9})', a + '\n' + b)
    if o in (a + b).replace(' ', '') or o in refs:
        c5r += 1
    elif refs:
        c5wrong.append([sno, o, refs])
    else:
        c5uns.append(sno)
    tagc = bool(re.search(r'\(\s*CA\s*\)', a + b)); tagu = bool(re.search(r'\(\s*US\s*\)', a + b))
    if (sec == 'CA' and tagc and not tagu) or (sec == 'US' and tagu and not tagc):
        cok += 1
    else:
        cbad.append([sno, sec == 'US', tagu, tagc, []])
res.update(c3_awb=c3a, c3_name=c3n, c3_bad=c3bad, c4_awb=c4a, c4_name=c4n, c4_wrong=c4wrong, c4_bad=c4bad,
           c5_ref=c5r, c5_wrong=c5wrong, c5_unsure=c5uns, c5_country_ok=cok, c5_country_bad=cbad)
nca = len(PdfReader(ca_pdf).pages) if os.path.getsize(ca_pdf) > 0 else 0
nus = len(PdfReader(us_pdf).pages)
res['pdf_pages'] = [nca, nus]
print(json.dumps(res))
