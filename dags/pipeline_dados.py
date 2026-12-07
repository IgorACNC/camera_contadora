"""DAG pipeline_dados: ingestão, preparação e disponibilização dos dados para treinamento.

Fluxo (uma vez por dia, sem catchup):

    ingerir_bootstrap ──> preparar_dataset ──> gerar_recortes ──┐
    ingerir_capturas ───────────────────────────────────────────┴──> validar_e_disponibilizar

- ingerir_bootstrap: confere o zip do dataset Roboflow, calcula o SHA-256 e conta imagens e
  rótulos por split.
- ingerir_capturas: copia as capturas concluídas do dashboard (dashboard.db, lido só para
  leitura) para a tabela `capturas` do banco Postgres `dados`. Sem dashboard.db, só registra.
- preparar_dataset / gerar_recortes: chamam os scripts de python/treino/ (mesmo código do venv).
- validar_e_disponibilizar: confere os recortes e grava python/datasets/recortes/manifesto.json,
  que é o que o treino (treinar_classicos.py) consome.

Todas as tarefas são idempotentes: rodar de novo dá o mesmo resultado, sem duplicar linhas.
A pasta python/ do projeto é montada em /opt/airflow/projeto/python (ver docker-compose.yml).
"""

import hashlib
import json
import sqlite3
import sys
import zipfile
from datetime import datetime
from pathlib import Path

from airflow.sdk import dag, get_current_context, task

PYTHON_DIR = Path("/opt/airflow/projeto/python")
ZIP = PYTHON_DIR / "aedes eggs.v6i.yolov8.zip"
RECORTES = PYTHON_DIR / "datasets" / "recortes"
DASHBOARD_DB = Path("/opt/airflow/capturas/dashboard.db")
SPLITS = ["train", "valid", "test"]
COLUNAS = ["id", "inicio", "origem", "ovos", "conf_media", "tempo_inferencia_ms", "foto", "foto_anotada"]


def _scripts():
    """Deixa os scripts de python/treino/ importáveis (import dentro das tarefas: o cv2 é pesado)."""
    caminho = str(PYTHON_DIR / "treino")
    if caminho not in sys.path:
        sys.path.insert(0, caminho)


@dag(
    dag_id="pipeline_dados",
    schedule="@daily",
    start_date=datetime(2026, 12, 1),
    catchup=False,
    max_active_runs=1,  # as tarefas reescrevem as mesmas pastas: uma execução por vez
    tags=["dengueradar"],
)
def pipeline_dados():
    @task
    def ingerir_bootstrap() -> dict:
        if not ZIP.exists():
            raise FileNotFoundError(f"dataset não encontrado: {ZIP}")
        sha = hashlib.sha256()
        with open(ZIP, "rb") as f:
            for bloco in iter(lambda: f.read(1 << 20), b""):
                sha.update(bloco)
        with zipfile.ZipFile(ZIP) as z:
            nomes = [n for n in z.namelist() if not n.endswith("/")]
        contagens = {
            s: {
                "imagens": sum(n.startswith(f"{s}/images/") for n in nomes),
                "rotulos": sum(n.startswith(f"{s}/labels/") for n in nomes),
            }
            for s in SPLITS
        }
        print(f"{ZIP.name}: sha256 {sha.hexdigest()} | {contagens}")
        return {"sha256": sha.hexdigest(), "contagens": contagens}

    @task
    def ingerir_capturas() -> dict:
        from airflow.providers.postgres.hooks.postgres import PostgresHook

        if not DASHBOARD_DB.exists():
            print(f"{DASHBOARD_DB} ainda não existe (dashboard sem capturas): nada a ingerir")
            return {"no_dashboard": 0, "novas": 0, "total_no_banco": None}
        with sqlite3.connect(f"file:{DASHBOARD_DB}?mode=ro", uri=True) as origem:
            linhas = origem.execute(f"SELECT {', '.join(COLUNAS)} FROM capturas WHERE status = 'ok'").fetchall()

        hook = PostgresHook(postgres_conn_id="dados")
        con = hook.get_conn()
        with con, con.cursor() as cur:  # o "with con" faz o commit
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS capturas (
                    id INTEGER PRIMARY KEY,  -- id da captura no dashboard
                    inicio TEXT NOT NULL,
                    origem TEXT NOT NULL,
                    ovos INTEGER,
                    conf_media DOUBLE PRECISION,
                    tempo_inferencia_ms DOUBLE PRECISION,
                    foto TEXT,
                    foto_anotada TEXT,
                    ingerido_em TIMESTAMPTZ NOT NULL DEFAULT now()
                )
                """
            )
            novas = 0
            for linha in linhas:
                cur.execute(
                    f"INSERT INTO capturas ({', '.join(COLUNAS)}) VALUES ({', '.join(['%s'] * len(COLUNAS))})"
                    " ON CONFLICT (id) DO NOTHING",
                    linha,
                )
                novas += cur.rowcount
            cur.execute("SELECT count(*) FROM capturas")
            total = cur.fetchone()[0]
        con.close()
        print(f"{len(linhas)} capturas concluídas no dashboard, {novas} novas; {total} no banco dados")
        return {"no_dashboard": len(linhas), "novas": novas, "total_no_banco": total}

    @task
    def preparar_dataset():
        _scripts()
        import preparar_dataset as script

        script.main()

    @task
    def gerar_recortes():
        _scripts()
        import gerar_recortes as script

        script.main()

    @task
    def validar_e_disponibilizar(bootstrap: dict, capturas: dict) -> dict:
        import numpy as np

        splits, grupos = {}, {}
        for s in SPLITS:
            d = np.load(RECORTES / f"{s}.npz")
            X, y = d["X"], d["y"]
            problemas = []
            if len(y) == 0:
                problemas.append("split vazio")
            if X.shape[1:] != (32, 32) or X.dtype != np.uint8:
                problemas.append(f"X com forma {X.shape} e tipo {X.dtype}, esperado N x 32 x 32 uint8")
            if not set(np.unique(y)) <= {0, 1}:
                problemas.append(f"y com valores {np.unique(y)}")
            elif len(y) and not 0.4 <= y.mean() <= 0.6:
                problemas.append(f"proporção de ovos {y.mean():.1%} fora de 40–60%")
            if problemas:
                raise ValueError(f"{s}: " + "; ".join(problemas))
            grupos[s] = set(d["grupo"].tolist())
            splits[s] = {"recortes": int(len(y)), "ovos": int(y.sum()), "grupos": len(grupos[s])}
        vazadas = grupos["train"] & (grupos["valid"] | grupos["test"])
        if vazadas:
            raise ValueError(f"{len(vazadas)} fotos do treino aparecem na validação/teste: {sorted(vazadas)[:5]}")

        manifesto = {
            "gerado_em": datetime.now().astimezone().isoformat(timespec="seconds"),
            "dag_run_id": get_current_context()["run_id"],
            "zip_sha256": bootstrap["sha256"],
            "splits": splits,
            "capturas_ingeridas": capturas,
        }
        (RECORTES / "manifesto.json").write_text(json.dumps(manifesto, indent=2, ensure_ascii=False), encoding="utf-8")
        print(json.dumps(manifesto, ensure_ascii=False))
        return manifesto

    bootstrap = ingerir_bootstrap()
    capturas = ingerir_capturas()
    preparado = preparar_dataset()
    recortes = gerar_recortes()
    bootstrap >> preparado >> recortes
    recortes >> validar_e_disponibilizar(bootstrap, capturas)


pipeline_dados()
