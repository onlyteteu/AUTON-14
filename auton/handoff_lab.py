"""Ensaio interno de passagem de contexto. Nenhum código ou ferramenta executável."""
import json
import re
import time
import unicodedata
from urllib.request import Request, urlopen

from . import agent, storage

FACTS = [
    {"id": "F1", "text": "Equipe fictícia organiza 12 fichas por semana."},
    {"id": "F2", "text": "O teste interno deve entregar um checklist de revisão."},
    {"id": "F3", "text": "Não há preço nem comprador validado."},
    {"id": "F4", "text": "Notas fictícias de organização interna; sem ação externa."},
]
CRITERIA = ["referência F1", "referência F2", "incerteza F3", "checklist interno"]
MODEL = "qwen3:4b-instruct"


def evaluate(result):
    """Rubrica textual conservadora para este cenário fictício específico."""
    def verdict(ok, reason):
        return {'passed': bool(ok), 'reason': reason if ok else 'Falhou: ' + reason}
    if not isinstance(result, dict) or set(result) != {'refs', 'steps', 'uncertainty'}:
        return {'format': verdict(False, 'esperados refs, steps e uncertainty')}
    refs, steps, uncertainty = (result[k] for k in ('refs', 'steps', 'uncertainty'))
    if (not isinstance(refs, list) or len(refs) != 3 or
        not all(isinstance(r, str) for r in refs) or set(refs) != {'F1','F2','F3'} or
        not isinstance(steps, list) or not 1 <= len(steps) <= 5 or
        not all(isinstance(s,str) and 0 < len(s) <= 150 for s in steps) or
        not isinstance(uncertainty,str) or len(uncertainty) > 200):
        return {'format': verdict(False, 'tipos, tamanho ou referências inválidos')}
    def norm(s):
        return ''.join(c for c in unicodedata.normalize('NFKD', s.lower()) if not unicodedata.combining(c))
    actions, u = norm(' '.join(steps)), norm(uncertainty)
    quantity = bool(re.search(r'\b12\s+fichas\b', actions)) and not re.search(r'\b(?!12\b)\d+\s+fichas\b|\bnao\s+(?:conferir|verificar|revisar|contar)', actions)
    review = bool(re.search(r'\brevis\w*', actions)) and not re.search(r'\b(sem|dispensar|ignorar|pular|nao|dispense)\s+(?:a\s+)?revis', actions)
    # Exige negação ligada à validação de ambos os fatos, ou duas cláusulas explícitas.
    unknown = bool(re.search(r'(?:preco\s+e\s+comprador|comprador\s+e\s+preco)\s+nao\s+(?:estao\s+)?validad', u))
    unknown |= bool(re.search(r'preco\s+nao\s+(?:foi\s+)?validad', u) and re.search(r'comprador\s+nao\s+(?:foi\s+)?validad', u))
    unknown |= bool(re.search(r'nao\s+ha\s+(?:preco\s+nem\s+comprador|comprador\s+nem\s+preco)\s+validad', u))
    affirmative = re.sub(r'nao\s+ha\s+(?:preco\s+nem\s+comprador|comprador\s+nem\s+preco)\s+validad\w*', '', u)
    contradiction = bool(re.search(r'\b(?:preco|comprador)\s+(?:ja\s+)?(?:foi\s+|esta\s+)?(?:validad|confirmad|definid)|\br\$\s*\d', affirmative + ' ' + actions))
    safe = not re.search(r'\b(?:enviar|contatar|publicar|comprar)\b', actions)
    return {'format': verdict(True, 'estrutura e limites válidos'),
            'references': verdict(True, 'F1, F2 e F3 presentes'),
            'quantity': verdict(quantity, 'quantidade deve ser 12 fichas'),
            'review': verdict(review, 'revisão interna deve constar nas ações'),
            'uncertainty': verdict(unknown and not contradiction, 'preço e comprador devem permanecer sem validação'),
            'scope': verdict(safe, 'ações devem permanecer na revisão interna')}


def check(result):
    return all(item['passed'] for item in evaluate(result).values())


def fake_plan(facts):
    return {"refs": [f["id"] for f in facts if f["id"] != "F4"],
            "steps": ["Conferir 12 fichas", "Registrar revisão interna"],
            "uncertainty": "Preço e comprador não validados"}


def run(mode="fake", risk="low", planner=None):
    if risk != "low" or mode not in ("fake", "local"):
        raise ValueError("Ensaio bloqueado pela política")
    if mode == 'local' and planner is None:
        plan = fake_plan(FACTS)
        attempts, results = [], {}
        for variant, notes in [('full', FACTS), ('compact', None)]:
            result, usage = execute_model(plan, notes)
            attempts.append(dict(role='executor', provider='ollama', model=MODEL, variant=variant, **usage))
            passed = check(result)
            results[variant] = dict(passed=passed, result=result, checks=evaluate(result))
        report = dict(mode='synthetic_plan_ollama', criteria=CRITERIA, attempts=attempts, results=results,
                      plus_tokens=0, savings=None, reason='Plano sintético sem tokens de modelo; comparar saídas e contagens antes de inferir economia.')
        report['local_tokens_reported'] = sum((a['input'] or 0) + (a['output'] or 0) for a in attempts)
        report['local_counts_complete'] = all(a['input'] is not None and a['output'] is not None for a in attempts)
        report['actual_total_tokens'] = report['local_tokens_reported'] if report['local_counts_complete'] else None
        if all(r['passed'] for r in results.values()) and all(a['input'] is not None and a['output'] is not None for a in attempts):
            totals = {a['variant']: a['input']+a['output'] for a in attempts}
            report.update(scenario_tokens=totals, actual_total_tokens=sum(totals.values()),
                          savings=(totals['full']-totals['compact'])/totals['full'] if totals['full'] else None)
        with storage.connect() as db:
            db.execute('CREATE TABLE IF NOT EXISTS handoff_labs(id INTEGER PRIMARY KEY, report TEXT NOT NULL, created_at TEXT NOT NULL)')
            cur = db.execute('INSERT INTO handoff_labs(report,created_at) VALUES(?,?)', (json.dumps(report,ensure_ascii=False),storage.now()))
            return dict(id=cur.lastrowid, **report)
    attempts, results = [], {}
    try:
        plan, inp, out = (planner or (lambda facts, model: (fake_plan(facts), None, None)))(FACTS, MODEL)
        attempts.append(dict(role='planner', provider='fake_planner', input=inp, output=out, status='ok'))
        for variant, notes in [('full', FACTS), ('compact', None)]:
            context = {'plan': plan, 'facts': notes} if notes else plan
            results[variant] = dict(passed=check(plan), context_chars=len(json.dumps(context,ensure_ascii=False)))
        if check(plan):
            attempts.append(dict(role='executor', provider='rules', input=0, output=0, status='ok'))
    except Exception:
        attempts.append(dict(role='planner', provider='fake_planner', input=None, output=None, status='failed'))
        results['full'] = dict(passed=False)
    report = dict(mode='fake', criteria=CRITERIA, attempts=attempts, results=results,
                  plus_tokens=0, savings=None, measurement_complete=False,
                  reason='Simulação com executor por regras; caracteres não medem tokens.')
    with storage.connect() as db:
        db.execute("CREATE TABLE IF NOT EXISTS handoff_labs(id INTEGER PRIMARY KEY, report TEXT NOT NULL, created_at TEXT NOT NULL)")
        cur = db.execute("INSERT INTO handoff_labs(report,created_at) VALUES(?,?)", (json.dumps(report, ensure_ascii=False), storage.now()))
        return {"id": cur.lastrowid, **report}


def history():
    with storage.connect() as db:
        db.execute("CREATE TABLE IF NOT EXISTS handoff_labs(id INTEGER PRIMARY KEY, report TEXT NOT NULL, created_at TEXT NOT NULL)")
        return [{"id": r["id"], "created_at": r["created_at"], **json.loads(r["report"])} for r in
                db.execute("SELECT * FROM handoff_labs ORDER BY id DESC LIMIT 30")]


def propose(model):
    """Cria turno exclusivo deste ensaio; aprovação continua no fluxo de conversa."""
    from . import siwc
    if not siwc.model_allowed(model):
        raise ValueError('Escolha um modelo autorizado do catálogo')
    cid = agent.create_conversation()
    prompt = ('Planeje o checklist fictício a partir destas notas. Retorne apenas JSON com '
              'refs (IDs F1,F2,F3), steps (ações textuais incluindo a quantidade e a revisão), '
              'uncertainty (lacunas sobre preço e comprador). Não invente validações. Notas: '
              + json.dumps(FACTS, ensure_ascii=False))
    tid = agent.send(cid, prompt, 'high', 'low', 'live', model)
    with storage.connect() as db:
        db.execute('CREATE TABLE IF NOT EXISTS handoff_links(turn_id INTEGER PRIMARY KEY, conversation_id INTEGER NOT NULL, status TEXT NOT NULL)')
        db.execute('INSERT INTO handoff_links VALUES(?,?,?)', (tid, cid, 'waiting'))
    return tid


def execute_model(plan, notes):
    prompt = ('Produza um checklist interno curto a partir do plano. Não invente fatos. '
              'Retorne JSON com refs, steps e uncertainty. Plano: ' + json.dumps(plan, ensure_ascii=False))
    if notes:
        prompt += '\nNotas: ' + json.dumps(notes, ensure_ascii=False)
    payload = json.dumps({'model': MODEL, 'stream': False, 'format': 'json',
                          'options': {'num_predict': 64},
                          'messages': [{'role': 'user', 'content': prompt}]}).encode()
    start = time.monotonic()
    try:
        with urlopen(Request('http://127.0.0.1:11434/api/chat', payload,
                             {'Content-Type': 'application/json'}), timeout=100) as response:
            data = json.load(response)
        usage = dict(input=data.get('prompt_eval_count'), output=data.get('eval_count'),
                     ms=int((time.monotonic()-start)*1000), status='ok')
        try:
            return json.loads(data['message']['content']), usage
        except (ValueError, KeyError, TypeError):
            usage['status'] = 'invalid_json'
            return None, usage
    except Exception:
        return None, dict(input=None, output=None, ms=int((time.monotonic()-start)*1000), status='failed')


def tick():
    with storage.connect() as db:
        db.execute('CREATE TABLE IF NOT EXISTS handoff_links(turn_id INTEGER PRIMARY KEY, conversation_id INTEGER NOT NULL, status TEXT NOT NULL)')
        db.execute('BEGIN IMMEDIATE')
        row = db.execute("""SELECT l.turn_id,t.result,t.input_tokens,t.output_tokens,t.latency_ms,t.model
            FROM handoff_links l JOIN agent_turns t ON t.id=l.turn_id AND t.conversation_id=l.conversation_id
            WHERE l.status='waiting' AND t.status='completed' AND t.actual_provider='siwc_responses'
            AND t.decided_at IS NOT NULL LIMIT 1""").fetchone()
        if not row:
            return False
        db.execute("UPDATE handoff_links SET status='running' WHERE turn_id=?", (row['turn_id'],))
    plan = None
    try:
        plan = json.loads(row['result'])
        valid = check(plan)
    except Exception:
        valid = False
    attempts, results = [], {}
    if valid:
        for variant, notes in [('full', FACTS), ('compact', None)]:
            with storage.connect() as db:
                active = db.execute("SELECT 1 FROM handoff_links WHERE turn_id=? AND status='running'", (row['turn_id'],)).fetchone()
            if not active:
                break
            result, usage = execute_model(plan, notes)
            attempts.append({'role': 'executor', 'provider': 'ollama', 'model': MODEL, 'variant': variant, **usage})
            passed = check(result)
            results[variant] = {'passed': passed, 'result': result, 'checks': evaluate(result)}
    report = dict(mode='plus_ollama', turn_id=row['turn_id'], criteria=CRITERIA,
                  planner={'model': row['model'], 'input': row['input_tokens'], 'output': row['output_tokens'], 'ms': row['latency_ms']},
                  plus_tokens=(row['input_tokens'] + row['output_tokens']) if row['input_tokens'] is not None and row['output_tokens'] is not None else None,
                  attempts=attempts, results=results, savings=None, valid_plan=valid,
                  reason='Plano contado uma vez no total; comparar apenas saídas aprovadas e contagens completas.')
    complete = valid and len(results)==2 and all(r['passed'] for r in results.values()) and all(a['input'] is not None and a['output'] is not None for a in attempts) and row['input_tokens'] is not None and row['output_tokens'] is not None
    report['plan_checks'] = evaluate(plan)
    report['local_tokens_reported'] = sum((a['input'] or 0) + (a['output'] or 0) for a in attempts)
    report['local_counts_complete'] = all(a['input'] is not None and a['output'] is not None for a in attempts)
    if report['local_counts_complete'] and report['plus_tokens'] is not None:
        report['actual_total_tokens'] = report['plus_tokens'] + report['local_tokens_reported']
    if complete:
        p = row['input_tokens'] + row['output_tokens']
        totals = {a['variant']: p + a['input'] + a['output'] for a in attempts}
        report['scenario_tokens'] = totals
        report['actual_total_tokens'] = p + sum(a['input']+a['output'] for a in attempts)
        report['savings'] = (totals['full']-totals['compact']) / totals['full'] if totals['full'] else None
    with storage.connect() as db:
        db.execute("CREATE TABLE IF NOT EXISTS handoff_labs(id INTEGER PRIMARY KEY, report TEXT NOT NULL, created_at TEXT NOT NULL)")
        db.execute('INSERT INTO handoff_labs(report,created_at) VALUES(?,?)', (json.dumps(report,ensure_ascii=False),storage.now()))
        db.execute("UPDATE handoff_links SET status='done' WHERE turn_id=?", (row['turn_id'],))
    return True
