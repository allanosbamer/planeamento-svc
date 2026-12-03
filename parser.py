"""
Parser del PDF de PLANEAMENTO (BAMER) -> HTML revisable.
Función principal: pdf_to_html(pdf_bytes, src_name) -> str
Extrae por coordenadas de columna: agrupa Obra -> EC -> items, con
las fechas 'Data Anx Fabr' y 'Expedição' por item.
"""
import io, re, html, datetime
from collections import defaultdict
import pdfplumber

DATE  = re.compile(r'^\d{2}\.\d{2}\.\d{4}$')
ITEM  = re.compile(r'^\d{1,2}\.\d{2}$')
OBRA  = re.compile(r'^(\d{6,7})\s*-\s*(.+)$')
ECNUM = re.compile(r'^\d{8}$')
# rangos x0 de columnas de fecha en filas de item
# centrados entre columnas: la posición varía ±5pt según el ancho de la tabla
DAF = (350, 400)   # Data Anx Fabr
EXP = (400, 470)   # Expedição

def _parse(pdf_bytes):
    rows = []
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        for p in pdf.pages:
            by = defaultdict(list)
            for w in p.extract_words():
                by[round(w['top'] / 2)].append(w)
            for k in sorted(by):
                rows.append(sorted(by[k], key=lambda x: x['x0']))

    def jt(row, xmax=None, xmin=None):
        return ' '.join(w['text'] for w in row
                        if (xmax is None or w['x0'] < xmax)
                        and (xmin is None or w['x0'] >= xmin)).strip()

    META_KW = ('Analisada', 'Designação EC', 'V/Req', 'Notas de Faturação',
               'AGUARDA', 'STAND-BY', 'CAMBIOS', 'FALTAS', 'Total ')
    def is_meta(t, row):
        if not t: return True
        if t.startswith('Estado:') or t.startswith('Cliente: BAMER') or t.startswith('Classificação'): return True
        if 'Pág.' in t and 'Susana' in t: return True
        if t == 'BAMER': return True
        if row[0]['text'] == 'Item' and 'Descrição' in t: return True
        if row[0]['text'] == 'Cliente' and ('Nº' in t or 'EC' in t): return True
        if t.startswith('Data') and ('Anx' in t or 'Cliente' in t or 'Fabr' in t): return True
        if t.startswith('Cliente') and 'Fabr' in t: return True
        if t == 'N/D' or t.startswith('NÃO NÃO') or (t.startswith('NÃO ') and len(t) < 8): return True
        return any(kw in t for kw in META_KW)

    obras = []; cur_obra = cur_ec = cur_estado = None
    orphan = []; pending = None; want_desig = False

    def push_item():
        nonlocal pending
        if pending and cur_ec is not None:
            cur_ec['items'].append(pending)
        pending = None

    for row in rows:
        t = jt(row)
        if not t: continue

        if t.startswith('Analisada') and 'Validação' in t:
            want_desig = True; orphan = []; continue
        if want_desig and cur_ec is not None:
            struct = (ITEM.match(row[0]['text']) or re.match(r'^\.\d', t)
                      or (row[0]['text'] == 'Item' and 'Descrição' in t)
                      or any(ECNUM.match(w['text']) and 95 < w['x0'] < 142 for w in row)
                      or (OBRA.match(t) and '(599)' not in t and 'BAMER' not in t and not t.startswith('Total')))
            if '@' in t and 'BAMER ESPAÑA' not in t and '(599)' not in t and not t.startswith('Total') and not t.startswith('Designação'):
                cur_ec['desig'] = (cur_ec['desig'] + ' ' + jt(row, xmin=160, xmax=445)).strip(); continue
            if cur_ec['desig'] and '_' in t and not any(h in t for h in ('Data','Anx','Fabr','Expedição','Cliente','Montar','Tool','Medidas','Aprovado','Item')) and row[0]['x0'] > 150 and not struct:
                cur_ec['desig'] = (cur_ec['desig'] + ' ' + jt(row, xmin=160, xmax=445)).strip(); continue
            if struct: want_desig = False
            else: continue

        if re.match(r'^\.\d', t) and any(k in t for k in ('FABRICO','COMERCIAL','PREPARAÇÃO','PREP','FATURAR','FECHO')):
            push_item(); orphan = []; cur_estado = t; continue

        mo = OBRA.match(t)
        if mo and '(599)' not in t and 'BAMER ESPAÑA' not in t and not t.startswith('Total') and row[0]['x0'] < 340:
            push_item(); orphan = []
            cur_obra = {'num': mo.group(1), 'name': mo.group(2).strip(), 'ecs': []}
            obras.append(cur_obra); cur_ec = None; continue

        ecn = [w for w in row if ECNUM.match(w['text']) and 95 < w['x0'] < 142]
        if ecn and cur_obra is not None and not any(DATE.match(w['text']) for w in row):
            push_item(); orphan = []
            cur_ec = {'ec': ecn[0]['text'], 'valor': '', 'estado': cur_estado, 'desig': '', 'items': []}
            cur_obra['ecs'].append(cur_ec); want_desig = False; continue

        if cur_ec is not None and cur_ec['valor'] == '' and '€' in t and not cur_ec['items'] and len(t) < 18:
            cur_ec['valor'] = t; continue

        if ITEM.match(row[0]['text']) and cur_ec is not None:
            push_item()
            desc = (' '.join(orphan) + ' ' + jt(row[1:], xmax=212)).strip(); orphan = []
            daf = exp = ''
            for w in row:
                if DATE.match(w['text']):
                    if DAF[0] <= w['x0'] < DAF[1]: daf = w['text']
                    elif EXP[0] <= w['x0'] < EXP[1]: exp = w['text']
            pending = {'item': row[0]['text'], 'desc': desc, 'daf': daf, 'exp': exp}; continue

        if is_meta(t, row):
            orphan = []; continue

        left = jt(row, xmax=212)
        if left and row[0]['x0'] < 212:
            if pending is not None and left.startswith('('):
                for w in row:
                    if DATE.match(w['text']):
                        if DAF[0] <= w['x0'] < DAF[1] and not pending['daf']: pending['daf'] = w['text']
                        elif EXP[0] <= w['x0'] < EXP[1] and not pending['exp']: pending['exp'] = w['text']
                pending['desc'] = (pending['desc'] + ' ' + left).strip()
            else:
                push_item(); orphan.append(left)
    push_item()
    return obras

# ---------- HTML ----------
def _week_label(src_name):
    if not src_name: return datetime.date.today().strftime('%d.%m.%Y')
    m = re.search(r'SEMANA[_ ](\d+)[_ ]([\d\-]+)[_ ]([A-Za-zÇãéó]+)', src_name, re.I)
    if m:
        return f"Semana {m.group(1)} · {m.group(2)} {m.group(3).lower()}"
    return src_name

def _est_class(e):
    e = (e or '').upper()
    if 'COMERCIAL' in e: return 'com'
    if 'FATURAR' in e or 'FECHO' in e: return 'fat'
    if 'FABRICO' in e: return 'fab'
    if 'PREP' in e or 'PREPARA' in e: return 'pre'
    return 'oth'
def _est_label(e): return (e or '').replace('.', '').strip() or '—'
def _esc(x): return html.escape(x or '')

def render_html(obras, src_name=''):
    week = _week_label(src_name)
    nob = len(obras); nec = sum(len(o['ecs']) for o in obras)
    nit = sum(len(e['items']) for o in obras for e in o['ecs'])
    nexp = sum(1 for o in obras for e in o['ecs'] for it in e['items'] if it['exp'])
    sec = []
    for ob in obras:
        ecs = []
        for e in ob['ecs']:
            cls = _est_class(e['estado']); items = e['items']
            if items:
                ir = ''.join(
                    f"<tr class='{'has-exp' if it['exp'] else ''}'>"
                    f"<td class='it'>{_esc(it['item'])}</td>"
                    f"<td class='desc'>{_esc(it['desc']) or '—'}</td>"
                    f"<td class='dt'>{_esc(it['daf']) or '<span class=b>—</span>'}</td>"
                    f"<td class='dt exp'>{_esc(it['exp']) or '<span class=b>—</span>'}</td></tr>"
                    for it in items)
            else:
                ir = "<tr><td colspan=4 class='noit'>Sin items en el descriptivo</td></tr>"
            ecs.append(
                f"<div class='ec' data-est='{cls}' data-txt=\"{_esc((e['ec']+' '+e['desig']+' '+' '.join(it['desc'] for it in items)).lower())}\">"
                f"<div class='echead'><span class='ecnum'>EC {_esc(e['ec'])}</span>"
                f"<span class='badge {cls}'>{_esc(_est_label(e['estado']))}</span>"
                f"<span class='val'>{_esc(e['valor'])}</span>"
                f"<span class='desig'>{_esc(e['desig'])}</span></div>"
                f"<table class='items'><thead><tr><th>Item</th><th>Descripción</th><th>Data Anx Fabr</th><th>Expedición</th></tr></thead>"
                f"<tbody>{ir}</tbody></table></div>")
        sec.append(
            f"<section class='obra' data-txt=\"{_esc((ob['num']+' '+ob['name']).lower())}\">"
            f"<h2><span class='onum'>{_esc(ob['num'])}</span> {_esc(ob['name'])} "
            f"<span class='ocount'>{len(ob['ecs'])} EC · {sum(len(e['items']) for e in ob['ecs'])} items</span></h2>"
            f"{''.join(ecs)}</section>")
    return _TEMPLATE.format(week=_esc(week), src=_esc(src_name),
                            gen=datetime.date.today().strftime('%d.%m.%Y'),
                            nob=nob, nec=nec, nit=nit, nexp=nexp, body=''.join(sec))

def pdf_to_html(pdf_bytes, src_name=''):
    return render_html(_parse(pdf_bytes), src_name)

_TEMPLATE = """<!doctype html><html lang=es><head><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1">
<title>Planeamiento {week}</title><style>
*{{box-sizing:border-box}}
body{{font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;margin:0;background:#eef0f3;color:#1d2430;font-size:14px}}
.estr{{position:absolute;opacity:0;pointer-events:none;width:0;height:0}}
header{{background:#1d2733;color:#fff;padding:18px 26px;position:sticky;top:0;z-index:20;box-shadow:0 2px 8px rgba(0,0,0,.15)}}
header h1{{margin:0;font-size:21px}} header .sub{{opacity:.8;font-size:13px;margin-top:3px}}
.stats{{display:flex;gap:14px;margin-top:12px;flex-wrap:wrap}}
.stats div{{background:rgba(255,255,255,.1);padding:6px 12px;border-radius:7px;font-size:13px}}
.stats b{{font-size:17px;display:block}}
.toolbar{{position:sticky;top:0;z-index:15;background:#fff;padding:10px 26px;border-bottom:1px solid #d8dde3;display:flex;gap:8px;align-items:center;flex-wrap:wrap}}
#q{{flex:1 1 100%;padding:9px 12px;border:1px solid #c4ccd4;border-radius:8px;font-size:15px;margin-bottom:4px}}
.pill{{font-size:13px;padding:7px 13px;border:1px solid #c8d0d8;border-radius:20px;cursor:pointer;user-select:none;background:#fff;color:#46505c}}
.pill.exp{{margin-left:auto}}
#f-all:checked~.toolbar label[for=f-all],#f-com:checked~.toolbar label[for=f-com],#f-pre:checked~.toolbar label[for=f-pre],#f-fab:checked~.toolbar label[for=f-fab],#f-fat:checked~.toolbar label[for=f-fat]{{background:#1d2733;color:#fff;border-color:#1d2733}}
#f-exp:checked~.toolbar label[for=f-exp]{{background:#1f8b46;color:#fff;border-color:#1f8b46}}
main{{padding:18px 26px 60px;max-width:1100px;margin:0 auto}}
.obra{{background:#fff;border-radius:11px;margin-bottom:18px;overflow:hidden;box-shadow:0 1px 3px rgba(0,0,0,.08)}}
.obra h2{{margin:0;padding:13px 18px;font-size:16px;background:#f4f6f8;border-bottom:1px solid #e3e8ed;display:flex;align-items:baseline;gap:10px;flex-wrap:wrap}}
.onum{{font-family:ui-monospace,Menlo,monospace;color:#5b6675;font-size:14px}}
.ocount{{margin-left:auto;font-size:12px;color:#7a8593;font-weight:400}}
.ec{{padding:12px 18px;border-bottom:1px solid #eef1f4}} .ec:last-child{{border-bottom:none}}
.echead{{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:7px}}
.ecnum{{font-family:ui-monospace,Menlo,monospace;font-weight:700;font-size:14px;color:#16202c}}
.val{{color:#46505c;font-size:13px}}
.desig{{color:#8a94a1;font-size:12px;flex:1;min-width:120px;text-align:right;font-family:ui-monospace,Menlo,monospace}}
.badge{{font-size:11px;font-weight:600;padding:2px 9px;border-radius:20px;text-transform:uppercase}}
.badge.com{{background:#e7eefb;color:#2d5bd0}}.badge.pre{{background:#fdf0d9;color:#b5781a}}
.badge.fab{{background:#dff3e4;color:#1f8b46}}.badge.fat{{background:#e6e9ee;color:#5a6675}}.badge.oth{{background:#eee;color:#666}}
table.items{{width:100%;border-collapse:collapse;font-size:13px}}
table.items th{{text-align:left;font-size:11px;text-transform:uppercase;color:#8a94a1;padding:5px 8px;border-bottom:1px solid #e3e8ed}}
table.items td{{padding:5px 8px;border-bottom:1px solid #f1f4f6;vertical-align:top}}
table.items tr:last-child td{{border-bottom:none}}
td.it{{font-family:ui-monospace,Menlo,monospace;color:#5b6675;white-space:nowrap;width:46px}}
td.desc{{font-weight:500}}
td.dt{{font-family:ui-monospace,Menlo,monospace;white-space:nowrap;width:108px;color:#2c3540}}
td.dt.exp{{color:#1f8b46;font-weight:600}} td.dt .b{{color:#cdd4dc;font-weight:400}}
tr.has-exp{{background:#f7fcf8}} td.noit{{color:#aab2bc;font-style:italic;padding:8px}}
#f-com:checked~main .ec:not([data-est=com]),#f-pre:checked~main .ec:not([data-est=pre]),#f-fab:checked~main .ec:not([data-est=fab]),#f-fat:checked~main .ec:not([data-est=fat]),#f-exp:checked~main .ec:not(:has(tr.has-exp)){{display:none}}
#f-com:checked~main .obra:not(:has(.ec[data-est=com])),#f-pre:checked~main .obra:not(:has(.ec[data-est=pre])),#f-fab:checked~main .obra:not(:has(.ec[data-est=fab])),#f-fat:checked~main .obra:not(:has(.ec[data-est=fat])),#f-exp:checked~main .obra:not(:has(tr.has-exp)){{display:none}}
.q-hide,.q-hide-obra{{display:none!important}}
.nojs-note{{display:none;background:#fff6e0;color:#8a6d2b;font-size:12px;padding:6px 26px;border-bottom:1px solid #f0e2bf}}
@media print{{body{{background:#fff;font-size:11px}}header{{position:static;color:#000;background:#fff;border-bottom:2px solid #000;box-shadow:none}}header h1,header .sub{{color:#000}}.stats div{{background:#f0f0f0}}.toolbar,.nojs-note{{display:none}}.obra{{box-shadow:none;border:1px solid #ccc;break-inside:avoid}}.ec{{break-inside:avoid}}}}
</style></head><body>
<input type=radio name=est id=f-all class=estr checked><input type=radio name=est id=f-com class=estr>
<input type=radio name=est id=f-pre class=estr><input type=radio name=est id=f-fab class=estr>
<input type=radio name=est id=f-fat class=estr><input type=checkbox id=f-exp class=estr>
<header><h1>Planeamiento semanal — Bamer Portugal</h1>
<div class=sub>{week} · origen: {src} · generado {gen}</div>
<div class=stats><div><b>{nob}</b>obras</div><div><b>{nec}</b>ECs</div><div><b>{nit}</b>items</div><div><b>{nexp}</b>con expedición</div></div></header>
<div class=toolbar><input id=q placeholder="Buscar obra, EC, descripción… (requiere navegador)">
<label class=pill for=f-all>Todos</label><label class=pill for=f-com>Comercial</label>
<label class=pill for=f-pre>Preparação</label><label class=pill for=f-fab>Fabrico</label>
<label class=pill for=f-fat>Faturar/Fecho</label><label class="pill exp" for=f-exp>Solo con expedición</label></div>
<noscript><div class="nojs-note" style="display:block">La búsqueda por texto necesita un navegador. Los filtros por estado y expedición funcionan igualmente.</div></noscript>
<main>{body}</main>
<script>
var q=document.getElementById('q');
function applySearch(){{var t=q.value.toLowerCase().trim();
document.querySelectorAll('.ec').forEach(function(ec){{var hit=!t||ec.dataset.txt.indexOf(t)>-1||ec.closest('.obra').dataset.txt.indexOf(t)>-1;ec.classList.toggle('q-hide',!hit);}});
document.querySelectorAll('.obra').forEach(function(ob){{var vis=Array.prototype.some.call(ob.querySelectorAll('.ec'),function(ec){{return getComputedStyle(ec).display!=='none';}});ob.classList.toggle('q-hide-obra',!vis);}});}}
if(q){{q.addEventListener('input',applySearch);}}
</script></body></html>"""
