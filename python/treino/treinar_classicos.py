"""Treina e compara os modelos clássicos "ovo" x "não-ovo" sobre as features HOG dos recortes.

Lê python/datasets/recortes/{train,valid,test}.npz (rode gerar_recortes.py antes) e:
- avalia, com os mesmos 5 folds agrupados por foto de origem (StratifiedGroupKFold no treino),
  o baseline (Regressão Logística) e os 3 modelos de comparação (KNN, Random Forest, MLP);
- otimiza os 3 modelos de comparação com Optuna (TPE, F1 médio da CV numa amostra de 30% das fotos
  do treino, por custo; os melhores parâmetros são reavaliados na CV completa);
- treina cada modelo no treino inteiro e mede na validação;
- escolhe o de maior F1 médio na CV, avalia UMA vez no teste e registra o modelo no MLflow.

Todo modelo é um Pipeline StandardScaler + classificador: a escala é ajustada só no fold de treino.
Experimentos no MLflow: am-baseline, am-comparacao e am-otimizacao (uma run aninhada por tentativa).
Modelo registrado: classificador-ovos-hog.

Saídas em python/runs/classicos/: cv_folds.csv, resumo.csv, optuna_<modelo>.csv,
predicoes_validacao.npz, predicoes_teste.npz, final.json e modelo_final.joblib.

Rodar da raiz do projeto:
  python/.venv/Scripts/python.exe python/treino/treinar_classicos.py
"""

import json
import sys
import tempfile
import time
from pathlib import Path

import joblib
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import optuna  # noqa: E402
import pandas as pd  # noqa: E402
import skops.io  # noqa: E402
from sklearn.base import clone  # noqa: E402
from sklearn.ensemble import RandomForestClassifier  # noqa: E402
from sklearn.linear_model import LogisticRegression  # noqa: E402
from sklearn.metrics import (  # noqa: E402
    ConfusionMatrixDisplay,
    accuracy_score,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import StratifiedGroupKFold, cross_val_score, cross_validate  # noqa: E402
from sklearn.neighbors import KNeighborsClassifier  # noqa: E402
from sklearn.neural_network import MLPClassifier  # noqa: E402
from sklearn.pipeline import make_pipeline  # noqa: E402
from sklearn.preprocessing import StandardScaler  # noqa: E402

from gerar_recortes import extrair_hog  # noqa: E402

PYTHON_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PYTHON_DIR))
from rastreio_mlflow import configurar  # noqa: E402  (antes do mlflow: silencia o aviso de agente)

import mlflow  # noqa: E402
import mlflow.sklearn  # noqa: E402
from mlflow.models import infer_signature  # noqa: E402

RECORTES = PYTHON_DIR / "datasets" / "recortes"
SAIDA = PYTHON_DIR / "runs" / "classicos"
MODELO_REGISTRADO = "classificador-ovos-hog"
METRICAS = ["f1", "accuracy", "precision", "recall", "roc_auc"]
N_FOLDS = 5
N_TENTATIVAS = 30
TIMEOUT_S = 900
FRACAO_AMOSTRA = 0.3
SEED = 0

BASELINE = "regressao_logistica"
MODELOS = {
    BASELINE: LogisticRegression(max_iter=2000, random_state=SEED),
    "knn": KNeighborsClassifier(),
    "random_forest": RandomForestClassifier(n_estimators=200, n_jobs=-1, random_state=SEED),
    "mlp": MLPClassifier(hidden_layer_sizes=(128,), early_stopping=True, max_iter=300, random_state=SEED),
}


def espaco_busca(nome, trial):
    """Parâmetros sorteados pelo Optuna para cada modelo de comparação."""
    if nome == "knn":
        return dict(
            n_neighbors=trial.suggest_int("n_neighbors", 1, 51, step=2),
            weights=trial.suggest_categorical("weights", ["uniform", "distance"]),
            p=trial.suggest_categorical("p", [1, 2]),
        )
    if nome == "random_forest":
        limitar = trial.suggest_categorical("limitar_profundidade", [False, True])
        return dict(
            n_estimators=trial.suggest_int("n_estimators", 100, 400),
            max_depth=trial.suggest_int("max_depth", 5, 30) if limitar else None,
            min_samples_leaf=trial.suggest_int("min_samples_leaf", 1, 10),
            max_features=trial.suggest_categorical("max_features", ["sqrt", "log2", 0.3]),
        )
    camadas = trial.suggest_int("n_camadas", 1, 2)
    return dict(
        hidden_layer_sizes=tuple(trial.suggest_int(f"neuronios_{i + 1}", 32, 256, log=True) for i in range(camadas)),
        alpha=trial.suggest_float("alpha", 1e-5, 1e-1, log=True),
        learning_rate_init=trial.suggest_float("learning_rate_init", 1e-4, 1e-2, log=True),
    )


def carregar(split):
    d = np.load(RECORTES / f"{split}.npz")
    return extrair_hog(d["X"]), d["y"], d["grupo"], d["imagem"]


def pipeline(modelo, **params):
    return make_pipeline(StandardScaler(), clone(modelo).set_params(**params))


def avaliar_cv(modelo, X, y, folds):
    """CV nos folds fixos. Devolve (resumo: média/dp de cada métrica, por_fold: lista de dicts)."""
    r = cross_validate(modelo, X, y, cv=folds, scoring=METRICAS, return_train_score=True, n_jobs=-1)
    por_fold = [
        {f"{lado}_{m}": float(r[f"{lado}_{m}"][i]) for lado in ("train", "test") for m in METRICAS} | {"fold": i}
        for i in range(len(folds))
    ]
    resumo = {}
    for lado, prefixo in (("train", "cv_treino"), ("test", "cv_valid")):
        for m in METRICAS:
            v = r[f"{lado}_{m}"]
            resumo[f"{prefixo}_{m}_media"] = float(v.mean())
            resumo[f"{prefixo}_{m}_dp"] = float(v.std())
    return resumo, por_fold


def metricas(y, y_pred, proba, prefixo):
    return {
        f"{prefixo}_f1": f1_score(y, y_pred),
        f"{prefixo}_accuracy": accuracy_score(y, y_pred),
        f"{prefixo}_precision": precision_score(y, y_pred),
        f"{prefixo}_recall": recall_score(y, y_pred),
        f"{prefixo}_roc_auc": roc_auc_score(y, proba),
    }


def logar_matriz(y, y_pred, titulo, arquivo):
    fig, ax = plt.subplots(figsize=(4, 4))
    ConfusionMatrixDisplay.from_predictions(y, y_pred, display_labels=["não-ovo", "ovo"], ax=ax, colorbar=False)
    ax.set_title(titulo)
    with tempfile.TemporaryDirectory() as tmp:
        caminho = Path(tmp) / arquivo
        fig.savefig(caminho, dpi=120, bbox_inches="tight")
        mlflow.log_artifact(str(caminho))
    plt.close(fig)


def treinar_e_validar(nome, modelo, dados):
    """Treina no treino inteiro e mede na validação, dentro da run ativa. Devolve (modelo, métricas, proba)."""
    Xtr, ytr, Xv, yv = dados
    inicio = time.perf_counter()
    modelo.fit(Xtr, ytr)
    tempo = time.perf_counter() - inicio
    proba = modelo.predict_proba(Xv)[:, 1]
    y_pred = (proba >= 0.5).astype(int)
    m = metricas(yv, y_pred, proba, "valid") | {"tempo_treino_s": tempo}
    mlflow.log_metrics(m)
    logar_matriz(yv, y_pred, f"{nome}: validação", "matriz_confusao_validacao.png")
    return modelo, m, proba


def rodar_run(nome, etapa, modelo, folds, dados, registros):
    """Run de um modelo com parâmetros fixos (baseline e comparação)."""
    with mlflow.start_run(run_name=nome) as run:
        mlflow.set_tags({"etapa": etapa, "features": "hog-324"})
        mlflow.log_params({k: str(v) for k, v in modelo[-1].get_params().items()})
        resumo, por_fold = avaliar_cv(modelo, dados[0], dados[1], folds)
        mlflow.log_metrics(resumo)
        modelo, m_valid, proba = treinar_e_validar(nome, modelo, dados)
    registros.append(dict(modelo=nome, etapa=etapa, run_id=run.info.run_id, resumo=resumo | m_valid,
                          por_fold=por_fold, ajustado=modelo, proba_valid=proba, params=modelo[-1].get_params()))
    print(f"  {nome:20s} [{etapa}] F1 CV {resumo['cv_valid_f1_media']:.4f} ± {resumo['cv_valid_f1_dp']:.4f}"
          f" | validação {m_valid['valid_f1']:.4f}")


def otimizar(nome, folds, amostra, dados, registros):
    """Optuna no modelo `nome`: uma run pai com o melhor resultado e uma run aninhada por tentativa.

    As tentativas usam `amostra` = (X, y, folds) e só o F1 de validação dos folds: no treino inteiro,
    uma tentativa de KNN ou RF passava dos 900 s. Os melhores parâmetros são reavaliados nos 5 folds
    completos, com todas as métricas, como os outros modelos.
    """
    Xtr, ytr = dados[0], dados[1]
    Xa, ya, folds_a = amostra

    def objetivo(trial):
        params = espaco_busca(nome, trial)
        with mlflow.start_run(run_name=f"{nome}_t{trial.number:02d}", nested=True):
            mlflow.log_params({k: str(v) for k, v in trial.params.items()})
            f1 = cross_val_score(pipeline(MODELOS[nome], **params), Xa, ya, cv=folds_a, scoring="f1", n_jobs=-1).mean()
            mlflow.log_metric("amostra_cv_valid_f1_media", f1)
        print(f"    tentativa {trial.number:2d}: F1 {f1:.4f} {trial.params}")
        return f1

    with mlflow.start_run(run_name=f"{nome}_optuna") as run:
        mlflow.set_tags({"etapa": "otimizado", "features": "hog-324", "sampler": "TPE"})
        estudo = optuna.create_study(direction="maximize", sampler=optuna.samplers.TPESampler(seed=SEED))
        inicio = time.perf_counter()
        estudo.optimize(objetivo, n_trials=N_TENTATIVAS, timeout=TIMEOUT_S)
        tempo_busca = time.perf_counter() - inicio

        params = espaco_busca(nome, optuna.trial.FixedTrial(estudo.best_params))
        resumo, por_fold = avaliar_cv(pipeline(MODELOS[nome], **params), Xtr, ytr, folds)
        historico = estudo.trials_dataframe()
        arquivo = SAIDA / f"optuna_{nome}.csv"
        historico.to_csv(arquivo, index=False)
        mlflow.log_artifact(str(arquivo))
        mlflow.log_params({k: str(v) for k, v in params.items()} | {"n_tentativas": len(estudo.trials)})
        mlflow.log_metrics(resumo | {"melhor_f1_amostra": estudo.best_value, "tempo_busca_s": tempo_busca})
        modelo, m_valid, proba = treinar_e_validar(nome, pipeline(MODELOS[nome], **params), dados)
    registros.append(dict(modelo=nome, etapa="otimizado", run_id=run.info.run_id, resumo=resumo | m_valid,
                          por_fold=por_fold, ajustado=modelo, proba_valid=proba, params=params,
                          n_tentativas=len(estudo.trials), tempo_busca_s=tempo_busca))
    print(f"  {nome:20s} [otimizado] {len(estudo.trials)} tentativas em {tempo_busca:.0f} s | F1 amostra "
          f"{estudo.best_value:.4f} | F1 CV {resumo['cv_valid_f1_media']:.4f} | validação {m_valid['valid_f1']:.4f}")


def main():
    inicio_total = time.perf_counter()
    SAIDA.mkdir(parents=True, exist_ok=True)
    optuna.logging.set_verbosity(optuna.logging.WARNING)

    print("Calculando HOG...")
    Xtr, ytr, gtr, _ = carregar("train")
    Xv, yv, _, _ = carregar("valid")
    Xte, yte, _, img_te = carregar("test")
    for split, X, y in (("treino", Xtr, ytr), ("validação", Xv, yv), ("teste", Xte, yte)):
        print(f"  {split:9s}: {X.shape[0]} recortes x {X.shape[1]} features, {y.mean():.1%} ovo")
    dados = (Xtr, ytr, Xv, yv)

    # Mesmos folds para todos os modelos e tentativas: a comparação fica justa
    divisao = StratifiedGroupKFold(n_splits=N_FOLDS, shuffle=True, random_state=SEED)
    folds = list(divisao.split(Xtr, ytr, gtr))
    # Amostra do Optuna: FRACAO_AMOSTRA das fotos do treino (fotos inteiras), com folds agrupados próprios
    fotos = np.unique(gtr)
    sorteadas = np.random.default_rng(SEED).choice(fotos, round(len(fotos) * FRACAO_AMOSTRA), replace=False)
    na_amostra = np.isin(gtr, sorteadas)
    Xa, ya = Xtr[na_amostra], ytr[na_amostra]
    amostra = (Xa, ya, list(divisao.split(Xa, ya, gtr[na_amostra])))
    print(f"  amostra do Optuna: {len(sorteadas)} fotos, {len(ya)} recortes")

    registros = []
    configurar("am-baseline")
    print("Baseline:")
    rodar_run(BASELINE, "baseline", pipeline(MODELOS[BASELINE]), folds, dados, registros)

    configurar("am-comparacao")
    print("Comparação:")
    for nome in ("knn", "random_forest", "mlp"):
        rodar_run(nome, "comparacao", pipeline(MODELOS[nome]), folds, dados, registros)

    configurar("am-otimizacao")
    print("Otimização (Optuna):")
    for nome in ("knn", "random_forest", "mlp"):
        otimizar(nome, folds, amostra, dados, registros)

    # Vencedor: maior F1 médio na CV entre o baseline e os otimizados; o teste é usado uma única vez
    candidatos = [r for r in registros if r["etapa"] in ("baseline", "otimizado")]
    vencedor = max(candidatos, key=lambda r: r["resumo"]["cv_valid_f1_media"])
    modelo = vencedor["ajustado"]
    proba_te = modelo.predict_proba(Xte)[:, 1]
    pred_te = (proba_te >= 0.5).astype(int)
    m_teste = metricas(yte, pred_te, proba_te, "teste")

    configurar("am-baseline" if vencedor["etapa"] == "baseline" else "am-otimizacao")
    with mlflow.start_run(run_id=vencedor["run_id"]):
        mlflow.log_metrics(m_teste)
        mlflow.set_tag("modelo_final", "sim")
        logar_matriz(yte, pred_te, f"{vencedor['modelo']}: teste", "matriz_confusao_teste.png")
        info = mlflow.sklearn.log_model(
            modelo, name="modelo", registered_model_name=MODELO_REGISTRADO,
            signature=infer_signature(Xte[:5], proba_te[:5]),
            # O MLflow salva com skops, que recusa por padrão tipos como as árvores do RF e o otimizador
            # do MLP. O modelo foi treinado agora, neste processo: os tipos dele são confiáveis.
            skops_trusted_types=skops.io.get_untrusted_types(data=skops.io.dumps(modelo)),
        )

    # Saídas para o notebook
    pd.DataFrame(
        [{"modelo": r["modelo"], "etapa": r["etapa"]} | f for r in registros for f in r["por_fold"]]
    ).to_csv(SAIDA / "cv_folds.csv", index=False)
    pd.DataFrame([{"modelo": r["modelo"], "etapa": r["etapa"]} | r["resumo"] for r in registros]).to_csv(
        SAIDA / "resumo.csv", index=False
    )
    np.savez(SAIDA / "predicoes_validacao.npz", y=yv,
             **{f"{r['modelo']}__{r['etapa']}": r["proba_valid"] for r in registros})
    np.savez(SAIDA / "predicoes_teste.npz", y=yte, y_pred=pred_te, proba=proba_te, imagem=img_te)
    joblib.dump(modelo, SAIDA / "modelo_final.joblib")
    tempo_total = time.perf_counter() - inicio_total
    final = {
        "modelo": vencedor["modelo"],
        "etapa": vencedor["etapa"],
        "params": {k: (v if isinstance(v, (int, float, str, bool, type(None))) else str(v))
                   for k, v in vencedor["params"].items()},
        "cv": {k: v for k, v in vencedor["resumo"].items() if k.startswith("cv_")},
        "validacao": {k: v for k, v in vencedor["resumo"].items() if k.startswith("valid_")},
        "teste": m_teste,
        "tempo_treino_s": vencedor["resumo"]["tempo_treino_s"],
        "tempo_total_s": tempo_total,
        "run_id": vencedor["run_id"],
        "versao_registrada": str(info.registered_model_version),
    }
    (SAIDA / "final.json").write_text(json.dumps(final, indent=2, ensure_ascii=False), encoding="utf-8")

    print("\nResumo (F1):")
    print(f"  {'modelo':20s} {'etapa':11s} {'CV treino':>10s} {'CV valid':>15s} {'validação':>10s}")
    for r in registros:
        s = r["resumo"]
        print(f"  {r['modelo']:20s} {r['etapa']:11s} {s['cv_treino_f1_media']:10.4f} "
              f"{s['cv_valid_f1_media']:8.4f} ± {s['cv_valid_f1_dp']:.4f} {s['valid_f1']:10.4f}")
    print(f"\nVencedor: {vencedor['modelo']} ({vencedor['etapa']}) {final['params']}")
    print("Teste: " + ", ".join(f"{k.removeprefix('teste_')} {v:.4f}" for k, v in m_teste.items()))
    print(f"{MODELO_REGISTRADO} versão {final['versao_registrada']} | saídas em {SAIDA}")
    print(f"Tempo total: {tempo_total / 60:.1f} min")


if __name__ == "__main__":
    main()
