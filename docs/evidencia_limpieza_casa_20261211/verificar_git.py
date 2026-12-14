import json, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
p = json.load(open(sys.argv[1], encoding='utf-8'))
E = [e for e in p['elementos'] if e['clase'] in ('WORKTREE', 'CLON_GIT') and e['accion'] != 'CONSERVAR']
def g(ruta, *a):
    r = subprocess.run(['git', '--no-optional-locks', '-C', ruta, *a], capture_output=True, text=True, encoding='utf-8', errors='replace')
    return r.returncode, r.stdout.strip()
def chk(e):
    r = e['ruta']; prob = []
    c, st = g(r, 'status', '--porcelain', '--ignored=no')
    if c: return (e, ['status falla'])
    sucio = [l for l in st.splitlines() if not l.startswith('??')]
    extra = [l for l in st.splitlines() if l.startswith('??') and not l.rstrip('/').endswith('.venv')]
    if sucio: prob.append(f'sucio {len(sucio)}')
    if extra and e['accion'] != 'ARCHIVAR_Y_RETIRAR': prob.append(f'sin seguimiento {len(extra)}')
    c, rem = g(r, 'branch', '-r', '--contains', 'HEAD')
    if not rem: prob.append('HEAD sin rama remota')
    if e['clase'] == 'CLON_GIT':
        c, s = g(r, 'stash', 'list')
        if s: prob.append('stash')
        c, b = g(r, 'for-each-ref', '--format=%(refname:short)', 'refs/heads')
        for rama in b.splitlines():
            c, rr = g(r, 'branch', '-r', '--contains', rama)
            if not rr: prob.append(f'rama local {rama} sin remoto')
    return (e, prob)
with ThreadPoolExecutor(8) as ex:
    res = list(ex.map(chk, E))
malos = [(e['accion'], e['ruta'], pr) for e, pr in res if pr]
print('revisados', len(res), 'con problemas', len(malos))
for m in malos[:30]: print(m)
