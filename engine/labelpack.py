"""Encrypt today's label PDFs for the public site (site/labels/today.json).

Usage: python3 -I labelpack.py <YYYY-MM-DD> "<tab e.g. 9th dec>" <canada.pdf> <usa.pdf> [checks.json]
Password: env QM_LABEL_PW, else the file .labelpw (staged from Quince\\Labels\\label-password.txt on the computer).
Never stored in state.json, the dashboards or the repo.
The labels carry customer names, addresses and phones, so only ciphertext goes public:
PBKDF2-SHA256 (310k) -> AES-256-GCM, one IV per file. Old labels are overwritten; past days live
in the Quince\\Labels folder on the computer.
"""
import base64, json, os, sys, datetime
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.primitives import hashes
from pypdf import PdfReader

B = os.path.dirname(os.path.abspath(__file__)) + '/'
ITER = 310000


def key_for(pw, salt):
    return PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=ITER).derive(pw.encode('utf-8'))


def main():
    day, tab, ca, us = sys.argv[1:5]
    checks = json.load(open(sys.argv[5])) if len(sys.argv) > 5 else []
    pwf = os.environ.get('QM_LABEL_PW_FILE', B + '.labelpw')
    pw = os.environ.get('QM_LABEL_PW') or (open(pwf, encoding='utf-8-sig').read().strip() if os.path.exists(pwf) else None)
    if not pw or len(pw) < 10:
        sys.exit('no label password (need 10+ characters)')
    salt = os.urandom(16)
    k = AESGCM(key_for(pw, salt))
    files, start = [], 1
    for code, title, path in (('ca', 'Canada', ca), ('us', 'USA', us)):
        n = len(PdfReader(path).pages)
        rng = 'S No %d-%d' % (start, start + n - 1) if n else 'none'
        name = 'Labels %s - %s (%s).pdf' % ('CANADA' if code == 'ca' else 'USA', tab, rng)
        iv = os.urandom(12)
        ct = k.encrypt(iv, open(path, 'rb').read(), code.encode())
        files.append({'code': code, 'title': title, 'range': rng, 'pages': n, 'name': name,
                      'iv': base64.b64encode(iv).decode(), 'ct': base64.b64encode(ct).decode()})
        start += n
    probe_iv = os.urandom(12)
    out = {'v': 1, 'date': day, 'tab': tab,
           'made': datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=5, minutes=30))).strftime('%Y-%m-%d %H:%M'),
           'total': sum(f['pages'] for f in files), 'checks': checks,
           'kdf': {'name': 'PBKDF2', 'hash': 'SHA-256', 'iter': ITER, 'salt': base64.b64encode(salt).decode()},
           'probe': {'iv': base64.b64encode(probe_iv).decode(),
                     'ct': base64.b64encode(k.encrypt(probe_iv, b'QM-LABELS-OK', b'probe')).decode()},
           'files': files}
    os.makedirs(B + 'site/labels', exist_ok=True)
    json.dump(out, open(B + 'site/labels/today.json', 'w'))
    # self-test: decrypt again with the same password
    k2 = AESGCM(key_for(pw, salt))
    for f, path in zip(files, (ca, us)):
        assert k2.decrypt(base64.b64decode(f['iv']), base64.b64decode(f['ct']), f['code'].encode()) == open(path, 'rb').read()
    print(json.dumps({'ok': True, 'date': day, 'total': out['total'], 'files': [(f['name'], f['pages']) for f in files]}))


if __name__ == '__main__':
    main()
