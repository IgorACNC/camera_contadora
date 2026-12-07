# Documentação

Esta pasta guarda os relatórios do projeto:

- [`Relatorio_CheckPoint_Sistemas_Embarcados_CESAR_School_2026.1.docx.pdf`](Relatorio_CheckPoint_Sistemas_Embarcados_CESAR_School_2026.1.docx.pdf): relatório do checkpoint (17/11).
- Relatório final (modelo SBC): [`Projeto_Embarcados_Grupo7.pdf`](Projeto_Embarcados_Grupo7.pdf), com a fonte editável em [`Projeto_Embarcados_Grupo7.docx`](Projeto_Embarcados_Grupo7.docx)
- Relatório de Aprendizado de Máquina (modelo SBC): [`../reports/Projeto_AM_Grupo7.pdf`](../reports/Projeto_AM_Grupo7.pdf), com as figuras em [`img/am/`](img/am/).
- [`img/arquitetura_mqtt.png`](img/arquitetura_mqtt.png): figura da arquitetura (ESP32-CAM, broker, serviço de contagem e dashboard, com os tópicos MQTT).

## Resultados do modelo

YOLO26s (run `ovos_yolo26s-2`), medido no conjunto de teste com conf 0,40 e `max_det=1000`.

| Métrica | Valor |
|---|---|
| Imagens de teste | 60 |
| Ovos reais | 2362 |
| Ovos contados | 2361 |
| Esquecidos | 198 (8,4%) |
| Falsos positivos | 197 |
| mAP50 | 0,944 |
| Precisão | 0,920 |
| Recall | 0,909 |
| MAE | 3,48 ovos/imagem |
| Desvio-padrão do erro | 7,98 |
| Limiar de confiança | 0,40 |

O erro se concentra em imagens com mais de 100 ovos (MAE 18,6). Até 100 ovos, o MAE fica em até 2.

Análise completa (validação × teste, faixas de densidade, piores imagens, gráficos e limitações): [avaliacao_modelo.md](avaliacao_modelo.md).
