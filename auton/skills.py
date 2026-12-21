"""Ensaios de habilidades candidatas; nunca promovem status ou executam código."""
from . import models, storage


def rehearse(skill_id, case_title):
    case_title = case_title.strip()
    if not 3 <= len(case_title) <= 200:
        raise ValueError("Novo caso deve ter de 3 a 200 caracteres")
    with storage.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("""SELECT s.id,s.status,v.id AS version_id,v.version,v.source_goal_id,
                           g.title AS source_title FROM skills s
                           JOIN skill_versions v ON v.skill_id=s.id AND v.version=s.version
                           JOIN goals g ON g.id=v.source_goal_id WHERE s.id=?""", (skill_id,)).fetchone()
        if not row:
            raise ValueError("Habilidade ou versão inexistente")
        if row["status"] != "candidate":
            raise ValueError("Apenas habilidade candidata pode ser ensaiada nesta etapa")
        if case_title.casefold() == row["source_title"].casefold():
            raise ValueError("Use um caso diferente do exercício de origem")
        output = models.fallback(case_title)
        passed = all(term in output.lower() for term in ("simulad", "valid", "revis"))
        detail = "Critérios textuais: simulação explícita, incerteza e revisão humana. Nenhuma validação comercial."
        run = db.execute("INSERT INTO skill_runs(skill_version_id,case_title,output,passed,detail,created_at) VALUES(?,?,?,?,?,?)",
                         (row["version_id"], case_title, output, int(passed), detail, storage.now()))
        storage.event(db, row["source_goal_id"], "skill_test",
                      f"Habilidade {skill_id} v{row['version']} ensaiada em novo caso fictício: {'passou' if passed else 'falhou'}.")
        return {"id": run.lastrowid, "skill_id": skill_id, "version": row["version"],
                "passed": passed, "output": output, "detail": detail}
