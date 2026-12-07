"""Gera o dataset de recortes "ovo" x "não-ovo" para os modelos clássicos.

Lê python/datasets/ovos/{train,valid,test} (rode preparar_dataset.py antes) e grava
python/datasets/recortes/{train,valid,test}.npz com:
- X: recortes em cinza, 32x32, uint8;
- y: 1 = ovo, 0 = não-ovo;
- grupo: foto de origem (nome antes de ".rf."), para validação cruzada agrupada;
- imagem: nome do arquivo de onde saiu o recorte.

Positivos: um recorte quadrado por caixa do rótulo, centrado nela, com lado max(w, h) x 1,5
(mínimo 16 px); no máximo 40 por imagem, sorteados.
Negativos: a mesma quantidade por imagem (mínimo 10), em posições aleatórias que não contêm o
centro de nenhuma caixa nem têm IoU > 0,1 com alguma caixa.

extrair_hog(X) dá as features HOG (324 por recorte) usadas pelos modelos clássicos.

Rodar da raiz do projeto:
  python/.venv/Scripts/python.exe python/treino/gerar_recortes.py
"""

from pathlib import Path

import cv2
import numpy as np
from skimage.feature import hog

PYTHON_DIR = Path(__file__).resolve().parent.parent
DATASET = PYTHON_DIR / "datasets" / "ovos"
SAIDA = PYTHON_DIR / "datasets" / "recortes"
SPLITS = ["train", "valid", "test"]
TAMANHO = 32
LADO_MIN = 16
FATOR_LADO = 1.5
MAX_POS_POR_IMAGEM = 40
MIN_NEG_POR_IMAGEM = 10
TENTATIVAS = 50
IOU_MAX_NEGATIVO = 0.1
SEED = 0
# HOG: células de 8x8 px, blocos de 2x2 células (passo de 1 célula), 9 orientações -> 3x3x2x2x9 = 324
HOG_PARAMS = dict(orientations=9, pixels_per_cell=(8, 8), cells_per_block=(2, 2), block_norm="L2-Hys")


def origem(img: Path) -> str:
    return img.stem.split(".rf.")[0]


def extrair_hog(X: np.ndarray) -> np.ndarray:
    """Features HOG (N x 324) de recortes N x 32 x 32 uint8."""
    return np.array([hog(x, **HOG_PARAMS) for x in X], dtype=np.float32)


def ler_caixas(rotulo: Path, largura: int, altura: int) -> np.ndarray:
    """Caixas do rótulo YOLO em pixels, como (cx, cy, w, h)."""
    linhas = [l.split() for l in rotulo.read_text().splitlines() if l.strip()] if rotulo.exists() else []
    if not linhas:
        return np.zeros((0, 4))
    c = np.array([[float(v) for v in l[1:5]] for l in linhas])
    return c * [largura, altura, largura, altura]


def janela(cx, cy, lado, largura, altura):
    """Quadrado (x0, y0, x1, y1) centrado em (cx, cy), deslocado para caber na imagem."""
    lado = min(lado, largura, altura)
    x0 = int(round(min(max(cx - lado / 2, 0), largura - lado)))
    y0 = int(round(min(max(cy - lado / 2, 0), altura - lado)))
    return x0, y0, x0 + int(round(lado)), y0 + int(round(lado))


def recortar(cinza, j):
    x0, y0, x1, y1 = j
    return cv2.resize(cinza[y0:y1, x0:x1], (TAMANHO, TAMANHO), interpolation=cv2.INTER_AREA)


def iou_com_caixas(j, caixas):
    x0, y0, x1, y1 = j
    bx0, by0 = caixas[:, 0] - caixas[:, 2] / 2, caixas[:, 1] - caixas[:, 3] / 2
    bx1, by1 = caixas[:, 0] + caixas[:, 2] / 2, caixas[:, 1] + caixas[:, 3] / 2
    inter = np.clip(np.minimum(x1, bx1) - np.maximum(x0, bx0), 0, None) * np.clip(
        np.minimum(y1, by1) - np.maximum(y0, by0), 0, None
    )
    return inter / ((x1 - x0) * (y1 - y0) + caixas[:, 2] * caixas[:, 3] - inter)


def negativo_valido(j, caixas):
    if not len(caixas):
        return True
    x0, y0, x1, y1 = j
    contem_centro = (caixas[:, 0] >= x0) & (caixas[:, 0] <= x1) & (caixas[:, 1] >= y0) & (caixas[:, 1] <= y1)
    return not contem_centro.any() and iou_com_caixas(j, caixas).max() <= IOU_MAX_NEGATIVO


def lado_positivo(caixa):
    return max(max(caixa[2], caixa[3]) * FATOR_LADO, LADO_MIN)


def mediana_global() -> float:
    """Mediana do lado dos positivos no treino, usada para negativos de imagens sem ovos."""
    lados = []
    for img in (DATASET / "train" / "images").iterdir():
        h, w = cv2.imread(str(img), cv2.IMREAD_GRAYSCALE).shape
        lados += [lado_positivo(c) for c in ler_caixas(DATASET / "train" / "labels" / (img.stem + ".txt"), w, h)]
    return float(np.median(lados))


def gerar_split(split, rng, lado_padrao):
    X, y, grupo, nomes = [], [], [], []
    perdidos = 0
    # Ordem por nome sem diferenciar maiúsculas, igual em Windows e Linux: a ordem decide o que o rng
    # sorteia para cada imagem (sorted(Path) só ignora maiúsculas no Windows).
    imagens = sorted((p for p in (DATASET / split / "images").iterdir() if p.is_file()), key=lambda p: p.name.lower())
    for img in imagens:
        cinza = cv2.imread(str(img), cv2.IMREAD_GRAYSCALE)
        altura, largura = cinza.shape
        caixas = ler_caixas(DATASET / split / "labels" / (img.stem + ".txt"), largura, altura)

        escolhidas = caixas
        if len(caixas) > MAX_POS_POR_IMAGEM:
            escolhidas = caixas[rng.choice(len(caixas), MAX_POS_POR_IMAGEM, replace=False)]
        lados = [lado_positivo(c) for c in escolhidas]
        for c, lado in zip(escolhidas, lados):
            X.append(recortar(cinza, janela(c[0], c[1], lado, largura, altura)))
            y.append(1)

        for _ in range(max(len(escolhidas), MIN_NEG_POR_IMAGEM)):
            for _ in range(TENTATIVAS):
                lado = rng.choice(lados) if lados else lado_padrao
                j = janela(rng.uniform(0, largura), rng.uniform(0, altura), lado, largura, altura)
                if negativo_valido(j, caixas):
                    X.append(recortar(cinza, j))
                    y.append(0)
                    break
            else:
                perdidos += 1

        n = len(y) - len(grupo)
        grupo += [origem(img)] * n
        nomes += [img.name] * n

    return (np.array(X, dtype=np.uint8), np.array(y, dtype=np.uint8), np.array(grupo), np.array(nomes),
            len(imagens), perdidos)


def main():
    if not (DATASET / "train" / "images").exists():
        raise SystemExit(f"{DATASET} não existe: rode python/treino/preparar_dataset.py antes")
    SAIDA.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(SEED)
    lado_padrao = mediana_global()
    print(f"Lado mediano dos positivos (treino): {lado_padrao:.1f} px")
    print("Split   Imagens  Positivos  Negativos  Grupos  Negativos não gerados")
    for split in SPLITS:
        X, y, grupo, nomes, n_imagens, perdidos = gerar_split(split, rng, lado_padrao)
        np.savez_compressed(SAIDA / f"{split}.npz", X=X, y=y, grupo=grupo, imagem=nomes)
        print(f"{split:<7} {n_imagens:>7}  {int(y.sum()):>9}  {int((y == 0).sum()):>9}  {len(set(grupo)):>6}"
              f"  {perdidos:>21}")
    print(f"Saída: {SAIDA}")


if __name__ == "__main__":
    main()
