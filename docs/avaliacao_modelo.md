# Avaliação do modelo de contagem de ovos

Números gerados por `python/treino/analisar_contagem.py` (ver [Como reproduzir](#9-como-reproduzir)).

## 1. Modelo e dados

- **Modelo:** YOLO26s, 1 classe ("ovo"), entrada 640×640. Treino de até 150 épocas com patience 30; a melhor época foi a 71. Aumento de dados com `flipud=0.5`. Inferência sempre com `max_det=1000`, porque o padrão de 300 caixas corta a contagem em imagens cheias.
- **Dataset:** Roboflow "aedes eggs v6" (mosquito-eggs / aedes-eggs-mntab, versão 6), licença CC BY 4.0: https://universe.roboflow.com/mosquito-eggs/aedes-eggs-mntab/dataset/6. As classes originais (aegypti e albopictus) foram unidas em "ovo".
- **Divisão:** treino 742 imagens, validação 87, teste 60. Foram removidas do treino as imagens cuja foto de origem também aparece na validação ou no teste, para o modelo não ser avaliado em fotos que já viu.

## 2. Como medimos

- **Limiar de confiança:** 0,40. Ele foi escolhido por dar o menor erro de contagem (MAE) na validação.
- **Acertos e erros:** cada caixa prevista é casada com no máximo uma caixa do rótulo, e vice-versa, quando as duas se sobrepõem com IoU ≥ 0,5. O casamento é guloso: os pares de maior IoU são casados primeiro.
  - **TP (acertos):** previstas casadas;
  - **FN (esquecidos):** ovos do rótulo sem par;
  - **FP (falsos):** previstas sem par.
- **Erro de contagem por imagem:** previsto − real. Positivo quer dizer que o modelo contou a mais.
  - **MAE:** média do erro absoluto;
  - **viés:** média do erro com sinal;
  - **dp:** desvio-padrão amostral do erro.

## 3. Detecção

Métricas do `model.val` do Ultralytics:

| Métrica | Validação | Teste |
|---|---|---|
| Precisão | 0,910 | 0,920 |
| Recall | 0,914 | 0,909 |
| mAP50 | 0,935 | 0,944 |
| mAP50-95 | 0,535 | 0,576 |

O teste, que o modelo nunca viu durante o treino nem na escolha do limiar, ficou igual ou melhor que a validação. Isso indica que o modelo generaliza e não está sobreajustado à validação.

## 4. Contagem (conf 0,40)

| Métrica | Validação (87 imagens) | Teste (60 imagens) |
|---|---|---|
| Ovos reais | 3100 | 2362 |
| Ovos previstos | 3171 (+2,3%) | 2361 (−0,0%) |
| Acertos (TP) | 2851 | 2164 |
| Esquecidos (FN) | 249 (8,0%) | 198 (8,4%) |
| Falsos (FP) | 320 | 197 |
| Viés (ovos/imagem) | +0,82 | −0,02 |
| dp do erro | 6,25 | 7,98 |
| MAE (ovos/imagem) | 2,77 | 3,48 |
| Mediana do erro absoluto | 1 | 1 |
| Erro absoluto máximo | 46 | 38 |
| RMSE | 6,27 | 7,91 |
| Erro % médio (imagens com ovos) | 10,8% | 8,1% |

No total, esquecidos e falsos quase se anulam: no teste, o modelo contou 2361 ovos para 2362 reais. Na imagem típica, o erro é de 1 ovo (mediana).

## 5. Erro por densidade

As imagens foram agrupadas pelo número de ovos reais.

**Teste:**

| Faixa (ovos) | Imagens | Ovos reais | FN | FP | MAE | dp | Viés |
|---|---|---|---|---|---|---|---|
| 0-10 | 20 | 127 | 4 | 5 | 0,45 | 1,15 | +0,05 |
| 11-30 | 21 | 398 | 22 | 31 | 1,38 | 2,04 | +0,43 |
| 31-100 | 11 | 581 | 39 | 45 | 2,00 | 3,01 | +0,55 |
| >100 | 8 | 1256 | 133 | 116 | 18,62 | 22,41 | −2,12 |

**Validação:**

| Faixa (ovos) | Imagens | Ovos reais | FN | FP | MAE | dp | Viés |
|---|---|---|---|---|---|---|---|
| 0-10 | 25 | 163 | 17 | 15 | 0,96 | 1,78 | −0,08 |
| 11-30 | 35 | 657 | 49 | 73 | 1,66 | 2,45 | +0,69 |
| 31-100 | 20 | 1047 | 73 | 70 | 2,45 | 3,28 | −0,15 |
| >100 | 7 | 1233 | 110 | 162 | 15,71 | 20,54 | +7,43 |

O erro se concentra nas imagens com mais de 100 ovos. No teste, essas 8 imagens têm 53% dos ovos, mas 67% dos esquecidos (133 de 198). Nelas o MAE é de 18,6 ovos. Até 100 ovos, o MAE fica em até 2 nos dois conjuntos.

A causa são os aglomerados. Com ovos encostados ou sobrepostos, o modelo tende a juntar dois ovos numa caixa (um esquecido) ou a dividir um ovo em duas (um falso).

## 6. Piores imagens (teste)

| Imagem | Real | Previsto | FN | FP |
|---|---|---|---|---|
| `5_png_jpg.rf.0d36a238…` | 197 | 159 | 42 | 4 |
| `69_png_jpg.rf.ebb79c90…` | 106 | 80 | 33 | 7 |
| `53_png_jpg.rf.9d2661fd…` | 177 | 201 | 0 | 24 |
| `156_png_jpg.rf.53212427…` | 103 | 123 | 3 | 23 |
| `121_png_jpg.rf.b5ecf968…` | 191 | 204 | 4 | 17 |

As 5 piores imagens do teste têm mais de 100 ovos. Os erros vão para os dois lados: em umas o modelo esquece ovos, em outras conta a mais.

## 7. Gráficos

Gerados pelo Ultralytics durante o treino (run `ovos_yolo26s-2`), sobre a validação.

![Curvas de treino](img/results.png)

*Curvas de perda (treino e validação) e de precisão, recall e mAP por época.*

![Curva precisão-recall](img/BoxPR_curve.png)

*Curva precisão × recall: a área sob ela é o mAP50 (0,935 na validação).*

![Curva F1](img/BoxF1_curve.png)

*F1 em função do limiar de confiança: mostra a faixa de limiares em que precisão e recall ficam equilibrados.*

![Matriz de confusão](img/confusion_matrix.png)

*Matriz de confusão "ovo" × fundo.* Atenção: ela usa conf 0,001 (padrão do `val`), não 0,40. Por isso mostra muito mais falsos positivos do que a contagem real do sistema. Os números de contagem estão na seção 4.

![Rótulos da validação](img/val_batch0_labels.jpg)

*Exemplo de imagens da validação com os ovos rotulados à mão.*

![Previsões da validação](img/val_batch0_pred.jpg)

*As mesmas imagens com as caixas previstas pelo modelo.*

## 8. Limitações

- **Escala da câmera:** no dataset, um ovo (~0,5 mm) ocupa ~23 px. Numa foto da palheta inteira pela OV2640 da ESP32-CAM, ele deve ocupar só 5–7 px, o que provavelmente é pequeno demais para o modelo. Isso ainda não foi medido com uma palheta real; os números deste documento valem para imagens na escala do dataset.
- **Alta densidade:** acima de 100 ovos, o erro sobe muito (MAE ~16–19), por causa dos aglomerados (seção 5).
- **Validação e teste não são totalmente independentes:** os dois compartilham 7 fotos de origem. A remoção de origens repetidas só foi feita no treino.

## 9. Como reproduzir

Da raiz do projeto, com o venv do treino (`python/.venv`) e o zip do dataset em `python/`:

```powershell
python/.venv/Scripts/python.exe python/treino/preparar_dataset.py
python/.venv/Scripts/python.exe python/treino/analisar_contagem.py
```

O primeiro monta `python/datasets/ovos/` a partir do zip. O segundo usa o modelo versionado (`python/runs/ovos_yolo26s-2/weights/best.pt`) e o limiar de `conf_contagem.txt`, e imprime todos os números deste documento. Ele não treina nada; `--modelo` e `--conf` permitem avaliar outro modelo ou outro limiar.
