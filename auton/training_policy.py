"""Preferência reversível restrita a exercícios internos de treinamento."""
from . import models, storage


def enabled(db):
    db.execute('CREATE TABLE IF NOT EXISTS training_preferences(id INTEGER PRIMARY KEY CHECK(id=1), automatic INTEGER NOT NULL)')
    row = db.execute('SELECT automatic FROM training_preferences WHERE id=1').fetchone()
    return bool(row[0]) if row else True


def set_enabled(value):
    with storage.connect() as db:
        enabled(db)
        db.execute('INSERT OR REPLACE INTO training_preferences VALUES(1,?)', (int(value),))
        storage.event(db, None, 'training_preference', 'Treinos internos automáticos ativados.' if value else 'Treinos internos em modo manual.')


def finish_if_safe(db, goal_id):
    if not enabled(db):
        return False
    p = db.execute('SELECT * FROM goal_policies WHERE goal_id=?', (goal_id,)).fetchone()
    usage = db.execute('SELECT provider,outcome FROM model_usage WHERE goal_id=?', (goal_id,)).fetchall()
    task = db.execute('SELECT result FROM tasks WHERE goal_id=? ORDER BY id DESC LIMIT 1', (goal_id,)).fetchone()
    if not (p and p['risk']=='low' and p['complexity']=='low' and usage and
            all(r['provider']=='deterministic' and r['outcome']=='ok' for r in usage) and
            task and task['result'] == models.fallback(p['context_summary'])):
        return False
    db.execute("UPDATE goals SET status='completed_auto',phase='done',updated_at=? WHERE id=?", (storage.now(), goal_id))
    db.execute("UPDATE projects SET status='checked_auto' WHERE goal_id=?", (goal_id,))
    storage.event(db, goal_id, 'automatic_training', 'Treino interno concluído por checagem objetiva. Sem aprovação humana, memória ou promoção de habilidade.')
    return True
