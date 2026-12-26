"""Label pre-check: PASS1 portal vs ODR sheet, PASS2 sheet vs export vs portal.
usage: check1.py OUTDIR RAW_TOOLRESULT LABELS_JSON EXPORT_XLSX
Writes OUTDIR/R.json, portal.json, ids.txt (label link ids in sheet order)."""
import sys, json, re, os
import openpyxl

out, raw, lj, xl = sys.argv[1:5]
os.makedirs(out, exist_ok=True)

def load_raw(p):
    o = json.load(open(p))
    t = o[0]['text'] if isinstance(o, list) else o
    if t.lstrip().startswith('"'):
        t = json.JSONDecoder().raw_decode(t.lstrip())[0]
    m = re.search(r'P\d\d:(.*?):PE', t, re.S)
    return json.loads(m.group(1))

def nsize(s):
    s = str(s or '').upper().replace(' ', '')
    if s.startswith('50X70') or s == 'THROW': return 'THROW'
    if 'KING' in s: return 'KING'
    if 'QUEEN' in s: return 'QUEEN'
    if 'TWIN' in s: return 'TWIN'
    return s

def ncol(c):
    c = str(c or '').upper().strip()
    return {'MINARAL': 'MINERAL'}.get(c, c)

R = [r[:5] for r in load_raw(raw)]
json.dump(R, open(os.path.join(out, 'R.json'), 'w'))
L = json.load(open(lj))

portal = {}   # awb -> info
dupes = False
for o, n, c, s, blocks in R:
    for b in blocks:
        awb, col, sz, q, sku, st, lid = b
        if not awb: continue
        if awb in portal: dupes = True
        portal[awb] = dict(order=o, cust=c, ship=s, col=col, size=sz, qty=q, sku=sku, st=st, lid=lid)
json.dump(portal, open(os.path.join(out, 'portal.json'), 'w'))

# PASS1
p1 = []
sheet_awbs = [x[5] for x in L]
for sec, sno, o, col, sz, awb, name in L:
    p = portal.get(awb)
    if not p: p1.append((sno, awb, 'not on portal')); continue
    if p['st'] != 'Open': p1.append((sno, awb, 'status ' + p['st']))
    if p['order'] != o: p1.append((sno, awb, 'order', o, p['order']))
    if ncol(p['col']) != ncol(col): p1.append((sno, awb, 'colour', col, p['col']))
    if nsize(p['size']) != nsize(sz): p1.append((sno, awb, 'size', sz, p['size']))
    if p['qty'] != 1: p1.append((sno, awb, 'qty', p['qty']))
    if not p['lid']: p1.append((sno, awb, 'no label link'))
open_portal = [a for a, p in portal.items() if p['st'] == 'Open']
extra = [a for a in open_portal if a not in set(sheet_awbs)]
nolabel = [a for a in open_portal if not portal[a]['lid']]
namediff = sum(1 for x in L if x[5] in portal and x[6].strip().lower() != portal[x[5]]['cust'].strip().lower())
print('PASS1 lines', len(L), 'portal open', len(open_portal), 'problems', p1)
print('  open on portal not in sheet:', extra)
print('  portal orders without label:', nolabel)
print('  name differs (ok):', namediff, ' dupes:', dupes or len(set(sheet_awbs)) != len(sheet_awbs))

# PASS2
wb = openpyxl.load_workbook(xl, read_only=True)
rows = list(wb.active.iter_rows(values_only=True))
h = [str(x) for x in rows[0]]
ix = {k: i for i, k in enumerate(h)}
def col(r, k): return r[ix[k]] if k in ix else None
ex = {}
for r in rows[1:]:
    a = str(col(r, 'lastMileTrackingNumber') or '')
    if a: ex[a] = r
p2 = []
for sec, sno, o, c, sz, awb, name in L:
    r = ex.get(awb)
    if r is None: p2.append((sno, awb, 'not in export')); continue
    p = portal.get(awb, {})
    if str(col(r, 'orderNumber')) != o: p2.append((sno, 'order', col(r, 'orderNumber')))
    if p and str(col(r, 'SKU')) != str(p.get('sku')): p2.append((sno, 'sku', col(r, 'SKU'), p.get('sku')))
    try: q = int(col(r, 'Qty'))
    except Exception: q = col(r, 'Qty')
    if q != 1: p2.append((sno, 'qty', q))
    v = str(col(r, 'Variant') or '')
    if ' / ' in v:
        vc, vs = v.split(' / ', 1)
        if ncol(vc) != ncol(c) or nsize(vs) != nsize(sz): p2.append((sno, 'variant', v, c, sz))
    lu = str(col(r, 'labelUrl') or '')
    if p.get('lid') and p['lid'] not in lu: p2.append((sno, 'labelUrl', lu[-40:]))
    dest = str(col(r, 'Shipping Destination') or '')
    is_ca = dest.strip().upper().endswith(', CA')
    if is_ca != (sec == 'CA'): p2.append((sno, 'country', dest, sec))
print('PASS2 (sheet vs export vs portal) problems', p2)
ids = [portal[a]['lid'] for a in sheet_awbs if a in portal and portal[a]['lid']]
open(os.path.join(out, 'ids.txt'), 'w').write(','.join(ids))
