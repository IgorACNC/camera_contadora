import argparse
import tempfile
from pathlib import Path

import numpy as np
import torch
from ultralytics import YOLO
from ultralytics.utils.metrics import box_iou

PYTHON_DIR = Path(__file__).resolve().parent.parent
DATASET = PYTHON_DIR / "datasets" / "ovos"
MODELO_PADRAO = PYTHON_DIR / "runs" / "ovos_yolo26s-2" / "weights" / "best.pt"
MAX_DET = 1000
IOU_MIN = 0.5
FAIXAS = [("0-10", 0, 10), ("11-30", 11, 30), ("31-100", 31, 100), (">100", 101, None)]


def ler_rotulo(arquivo, largura, altura):
    """Caixas do rótulo YOLO (cx cy w h normalizados) em xyxy, pixels."""
    linhas = [l.split() for l in arquivo.read_text().splitlines() if l.strip()]
    if not linhas:
        return torch.zeros((0, 4))
    cx, cy, w, h = torch.tensor([[float(v) for v in l[1:5]] for l in linhas]).T
    return torch.stack([(cx - w / 2) * largura, (cy - h / 2) * altura, (cx + w / 2) * largura, (cy + h / 2) * altura], 1)


def casar(previstas, reais):
    """Casamento guloso 1-para-1 por IoU >= IOU_MIN. Devolve o número de acertos (TP)."""
    if not len(previstas) or not len(reais):
        return 0
    iou = box_iou(previstas, reais)
    i, j = torch.nonzero(iou >= IOU_MIN, as_tuple=True)
    ordem = torch.argsort(iou[i, j], descending=True)
    usadas_p, usadas_r = set(), set()
    for k in ordem.tolist():
        p, r = int(i[k]), int(j[k])
        if p not in usadas_p and r not in usadas_r:
            usadas_p.add(p)
            usadas_r.add(r)
    return len(usadas_p)


def contar(model, split, conf):
    """Uma linha por imagem: (nome, real, previsto, TP, FN, FP)."""
    pasta = DATASET / split
    linhas = []
    for r in model.predict(source=str(pasta / "images"), conf=conf, max_det=MAX_DET, imgsz=640, stream=True,
                           verbose=False):
        altura, largura = r.orig_shape
        reais = ler_rotulo(pasta / "labels" / (Path(r.path).stem + ".txt"), largura, altura)
        previstas = r.boxes.xyxy.cpu()
        tp = casar(previstas, reais)
        linhas.append((Path(r.path).name, len(reais), len(previstas), tp, len(reais) - tp, len(previstas) - tp))
    return linhas


def imprimir_split(nome, m, linhas):
    reais = np.array([l[1] for l in linhas])
    prev = np.array([l[2] for l in linhas])
    tp, fn, fp = (np.array([l[k] for l in linhas]).sum() for k in (3, 4, 5))
    erro = prev - reais
    absoluto = np.abs(erro)
    com_ovos = reais > 0
    pct = absoluto[com_ovos] / reais[com_ovos] * 100

    print(f"\n===== {nome} ({len(linhas)} imagens) =====")
    print("Detecção (model.val):")
    print(f"  Precisão {m.box.mp:.3f} · Recall {m.box.mr:.3f} · mAP50 {m.box.map50:.3f} · mAP50-95 {m.box.map:.3f}")
    print("Contagem:")
    print(f"  Reais {reais.sum()} · Previstos {prev.sum()} ({(prev.sum() / reais.sum() - 1) * 100:+.1f}%)")
    print(f"  TP {tp} · FN {fn} ({fn / reais.sum() * 100:.1f}%) · FP {fp}")
    print(f"  Precisão de contagem {tp / prev.sum():.3f} · Recall de contagem {tp / reais.sum():.3f}")
    print("Erro por imagem (previsto - real):")
    print(f"  Viés {erro.mean():+.2f} · dp {erro.std(ddof=1):.2f}")
    print(f"  MAE {absoluto.mean():.2f} (dp {absoluto.std(ddof=1):.2f}) · mediana {np.median(absoluto):.0f}"
          f" · máx {absoluto.max()} · RMSE {np.sqrt((erro ** 2).mean()):.2f}")
    print(f"  Erro % (imagens com ovos): média {pct.mean():.1f} · dp {pct.std(ddof=1):.1f} · mediana {np.median(pct):.1f}")

    print("Faixas de densidade (ovos reais):")
    print(f"  {'faixa':>7} {'n':>3} {'reais':>6} {'FN':>5} {'FP':>5} {'MAE':>6} {'dp':>6} {'viés':>6}")
    for rotulo, lo, hi in FAIXAS:
        sel = (reais >= lo) & ((reais <= hi) if hi is not None else True)
        if not sel.any():
            print(f"  {rotulo:>7}   0")
            continue
        fn_f = sum(l[4] for l, s in zip(linhas, sel) if s)
        fp_f = sum(l[5] for l, s in zip(linhas, sel) if s)
        dp = erro[sel].std(ddof=1) if sel.sum() > 1 else 0.0
        print(f"  {rotulo:>7} {sel.sum():>3} {reais[sel].sum():>6} {fn_f:>5} {fp_f:>5} {absoluto[sel].mean():>6.2f}"
              f" {dp:>6.2f} {erro[sel].mean():>+6.2f}")

    print("5 piores imagens (|erro|):")
    for l in sorted(linhas, key=lambda l: abs(l[2] - l[1]), reverse=True)[:5]:
        print(f"  {l[0]}: real {l[1]} · previsto {l[2]} · FN {l[4]} · FP {l[5]}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--modelo", default=str(MODELO_PADRAO))
    parser.add_argument("--conf", type=float, help="limiar de confiança (padrão: conf_contagem.txt do modelo)")
    args = parser.parse_args()
    conf = args.conf if args.conf is not None else float((Path(args.modelo).parent / "conf_contagem.txt").read_text())
    model = YOLO(args.modelo)
    print(f"Modelo: {args.modelo} · conf {conf:.2f} · max_det {MAX_DET}")

    with tempfile.TemporaryDirectory() as tmp:  # o model.val grava em project/name; fora do repo
        # (split do data.yaml, pasta do dataset)
        for split, pasta, nome in (("val", "valid", "VALIDAÇÃO"), ("test", "test", "TESTE")):
            m = model.val(data=str(DATASET / "data.yaml"), split=split, max_det=MAX_DET, imgsz=640, workers=0,
                          plots=False, verbose=False, project=tmp, name=split)
            imprimir_split(nome, m, contar(model, pasta, conf))


if __name__ == "__main__":
    main()
