# camera_contadora — contagem de ovos de *Aedes aegypti* em ovitrampas

Sistema IoT que fotografa ovitrampas com uma **ESP32-CAM** e conta os ovos de *Aedes aegypti* com um modelo **YOLO**. O dashboard pede a foto via **MQTT**, um serviço Python roda o modelo e o resultado aparece no dashboard em tempo real.

Projeto das disciplinas **Sistemas Embarcados** e **Aprendizado de Máquina** (CESAR School) — Grupo 7, **DengueRadar**.

A ovitrampa é a armadilha usada para monitorar o *Aedes aegypti* pelos ovos que as fêmeas depositam nela. O DengueRadar automatiza essa contagem: a câmera fotografa a palheta, o modelo YOLO26s conta os ovos e o dashboard mostra a série histórica, as métricas do modelo e uma API de inferência. A parte de Aprendizado de Máquina inclui a EDA, a comparação com modelos clássicos (HOG + MLP), o pipeline de dados no Airflow e o rastreamento de experimentos no MLflow.

Google Sites: https://sites.google.com/cesar.school/grupo3-projeto1/in%C3%ADcio

Relatório de Aprendizado de Máquina (modelo SBC): [`reports/Projeto_AM_Grupo7.pdf`](reports/Projeto_AM_Grupo7.pdf), com a fonte editável em [`reports/Projeto_AM_Grupo7.docx`](reports/Projeto_AM_Grupo7.docx).

## Equipe

| Nome | GitHub |
|------|--------|
| Arthur L. Pacheco | `@arthurlealp` |
| Bruno C. Feitosa | `@BrunofCarvalhoo` |
| Guilherme C. Almeida | `@GuiCalmeida87` |
| Igor A. C. N. Couto | `@IgorACNC` |
| Lucas S. M. Caldas | `@Souto1002` |
| Raul V. F. Silva | `@raulferraz85` |
| William M. J. Souza | `@william-mjsouza` |

## Requisitos das disciplinas

**Sistemas Embarcados**

- ✅ ESP32 (ESP32-CAM) com o sensor de imagem OV2640 e o LED de flash como atuador ([Firmware](#firmware-da-câmera-outro-repositório))
- ✅ Wi-Fi + MQTT (Mosquitto) ([MQTT](#mqtt))
- ✅ Firmware PlatformIO + FreeRTOS (task `mqtt_camera`)
- ✅ Dashboard em tempo real ([Dashboard](#dashboard-tempo-real))
- ✅ Relatório CSBC ([`docs/Projeto_Embarcados_Grupo7.pdf`](docs/Projeto_Embarcados_Grupo7.pdf))
- ✅ Estrutura do repositório ([Estrutura de pastas](#estrutura-de-pastas))
- ✅ Relatório por e-mail (bônus) ([Enviar relatório PDF por e-mail](#enviar-relatório-pdf-por-e-mail))
- IPv6 (bônus opcional): não implementado; o firmware usa o core Arduino 2.0.17, sem suporte a IPv6 no WiFiClient/PubSubClient

**Aprendizado de Máquina**

- ✅ EDA e preparação dos dados ([`notebooks/01_eda.ipynb`](notebooks/01_eda.ipynb))
- ✅ Validação (holdout + k-fold agrupado) e otimização com Optuna ([`notebooks/02_modelagem.ipynb`](notebooks/02_modelagem.ipynb))
- ✅ Baseline + KNN, Random Forest e MLP ([`notebooks/02_modelagem.ipynb`](notebooks/02_modelagem.ipynb))
- ✅ MLflow: 3 experimentos + Model Registry ([MLflow](#mlflow-rastreamento-de-experimentos-e-registro-do-modelo))
- ✅ Airflow ([`dags/pipeline_dados.py`](dags/pipeline_dados.py))
- ✅ API de inferência ([API de inferência](#api-de-inferência))
- ✅ Dashboard com as métricas do modelo ([Dashboard](#dashboard-tempo-real))
- ✅ Docker Compose com um comando ([Rodar com Docker](#rodar-com-docker))
- ✅ Relatório SBC ([`reports/Projeto_AM_Grupo7.pdf`](reports/Projeto_AM_Grupo7.pdf))

## Arquitetura

```
ESP32-CAM ◄── ovitrampa/cam1/capturar ──── dashboard / captura_mqtt.py
    │
    └──────── ovitrampa/cam1/foto (JPEG) ──► servico_contagem.py (YOLO26s)
                                                   │
dashboard ◄── ovitrampa/cam1/contagem (JSON) ──────┘
dashboard ◄── ovitrampa/servico/status (online/offline, retido)

Todas as mensagens passam pelo Mosquitto no PC (porta 1883).
```

![Arquitetura MQTT](docs/img/arquitetura_mqtt.png)

1. O dashboard (ou o `captura_mqtt.py`) publica um pedido em `ovitrampa/cam1/capturar`.
2. A ESP32-CAM tira uma foto SVGA (800x600) e publica o JPEG em `ovitrampa/cam1/foto`.
3. O `servico_contagem.py` recebe a foto, roda o YOLO e salva a original e a anotada em `capturas/`.
4. O serviço publica o resultado em JSON em `ovitrampa/cam1/contagem`, e o dashboard mostra.

### Hardware

![Esquemático](schematics/circuit_image.png)

ESP32-CAM AI Thinker com o programador ESP32-CAM-MB. Detalhes e pinos da câmera em [`schematics/README.md`](schematics/README.md).

## Como rodar tudo

Passo a passo do zero até o dashboard contando ovos. Os comandos rodam no PowerShell, a partir da raiz do repositório.

### 0. Pré-requisitos

| O quê | Para quê |
|-------|----------|
| Python 3.13 | serviço de contagem e backend do dashboard |
| Node.js 20+ | compilar o frontend do dashboard |
| [Mosquitto](https://mosquitto.org/download/) | broker MQTT no PC |
| VS Code + PlatformIO | só para gravar o firmware na câmera |
| GPU NVIDIA (opcional) | acelera o YOLO; sem ela roda na CPU, mais devagar |

### 1. Clonar com o submódulo do firmware

```powershell
git clone --recurse-submodules https://github.com/IgorACNC/camera_contadora.git
cd camera_contadora
```

### 2. Instalar (uma vez só)

```powershell
python -m venv python/.venv
python/.venv/Scripts/python.exe -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cu126
python/.venv/Scripts/python.exe -m pip install -r python/requirements-treino.txt -r python/requirements-dashboard.txt
cd dashboard-web; npm install; npm run build; cd ..
Copy-Item .env.example .env   # depois preencha o SMTP e os destinatários do relatório
```

O modelo treinado já vem no repositório: `python/runs/ovos_yolo26s-2/weights/best.pt`, com o limiar em `conf_contagem.txt`. Não é preciso treinar.

### 3. Configurar o Mosquitto

No `mosquitto.conf`, deixe:

```
listener 1883
allow_anonymous true
```

Reinicie o serviço do Mosquitto. Se a câmera não conectar, veja [MQTT](#mqtt): firewall e rede privada.

### 4. Gravar a câmera (só com a ESP32-CAM)

1. Descubra o IP do PC na rede Wi-Fi com `ipconfig` (campo "Endereço IPv4" do adaptador Wi-Fi).
2. No submódulo `esp32-esp8266/`, copie `include/secrets.example.h` para `include/secrets.h` e preencha `WIFI_SSID`, `WIFI_PASSWORD` e `MQTT_HOST` (o IP do passo 1). A rede precisa ser de 2.4 GHz.
3. Grave com o PlatformIO, como explicado no README do submódulo. O Serial deve mostrar `MQTT conectado`.

> Se o IP do PC mudar (DHCP), a câmera mostra `MQTT falhou, state=-2`. Atualize o `MQTT_HOST` ou reserve o IP no roteador.

Sem câmera? Pule este passo e use o `--simular` no passo 5.

### 5. Rodar

```powershell
# Terminal 1 — serviço de contagem (obrigatório, deixe aberto)
python/.venv/Scripts/python.exe applications/contador/servico_contagem.py

# Terminal 2 — dashboard
python/.venv/Scripts/python.exe python/servidor_dashboard.py              # com a câmera
python/.venv/Scripts/python.exe python/servidor_dashboard.py --simular    # sem câmera (fotos do dataset)
```

Abra **http://localhost:8000** e clique em **Capturar agora**.

### 6. Conferir que funcionou

- A pílula do dashboard mostra **Contador online**.
- Ao capturar, as etapas vão de pedido → contando → pronto, e aparecem a contagem e a foto anotada.
- O Terminal 1 mostra a mesma contagem.
- As fotos ficam em `capturas/`, e as anotadas em `capturas/anotadas/`.

Mais detalhes: [Dashboard](#dashboard-tempo-real) · [Serviço de contagem](applications/contador/README.md) · [Modelo YOLO](#modelo-yolo-contagem).

## Rodar com Docker

Alternativa aos passos 2, 3 e 5: sobe tudo com um comando. Só precisa do Docker (com Compose).

| Serviço | Porta no PC | O que faz |
|---|---|---|
| `mosquitto` | 1883 | Broker MQTT |
| `contador` | — | Serviço de contagem (YOLO, CPU) |
| `dashboard` | 8000 | Dashboard e API (FastAPI + React) |
| `postgres` | — (só rede interna) | Postgres 17 com os bancos `airflow`, `mlflow` e `dados` |
| `mlflow` | 5000 | Servidor MLflow (tracking e Model Registry no Postgres, artefatos no volume `mlflow-artefatos`) |
| `airflow` | 8080 | Airflow 3 (standalone) com a DAG `pipeline_dados` |

```sh
cp .env.example .env                              # opcional: SMTP do relatório e senha do Postgres
docker compose up --build                         # com a ESP32-CAM
DASHBOARD_ARGS=--simular docker compose up --build  # sem câmera (fotos do dataset)
```

No PowerShell, para simular: `$env:DASHBOARD_ARGS="--simular"; docker compose up --build`.

- **Dashboard:** http://localhost:8000.
- **Câmera:** o `MQTT_HOST` do `secrets.h` continua sendo o IP do PC. A porta 1883 do container é publicada no PC (libere no firewall, como no passo 3).
- **Capturas:** ficam no volume `capturas`, compartilhado entre o contador e o dashboard (inclui o `dashboard.db`). Para copiar: `docker compose cp contador:/app/capturas ./capturas`.
- **GPU NVIDIA:** a imagem usa o PyTorch de CPU. Para CUDA, defina `TORCH_INDEX_URL=https://download.pytorch.org/whl/cu126` antes do build e adicione `gpus: all` ao serviço `contador` no `docker-compose.yml`.
- **Postgres:** usuário e senha vêm do `.env` (`POSTGRES_USER`, `POSTGRES_PASSWORD`). Sem eles, o padrão é `dengueradar`/`dengueradar`, aceitável só porque o Postgres não é publicado fora do Compose. A senha fica gravada no volume `postgres-dados` na primeira subida.
- **Airflow:** http://localhost:8080. O login está **desligado** (todos entram como admin, `SIMPLE_AUTH_MANAGER_ALL_ADMINS`), só para uso local: não exponha a porta 8080 fora do PC.
  - A DAG `pipeline_dados` (`dags/pipeline_dados.py`) roda uma vez por dia e faz:
    1. a ingestão do zip do dataset (SHA-256 e contagens);
    2. a ingestão das capturas concluídas do dashboard para a tabela `capturas` do banco `dados`;
    3. o `preparar_dataset.py` e o `gerar_recortes.py`;
    4. a validação dos recortes (formato, classes, proporção e fotos sem vazamento entre splits).
  - Ela grava `python/datasets/recortes/manifesto.json`. As tarefas são idempotentes.
  - **Disparar na hora:** pelo botão *Trigger* da UI, ou `docker compose exec airflow airflow dags trigger pipeline_dados`.
  - **Onde ficam os dados:** a pasta `python/` do PC é montada no container, então os dados preparados caem em `python/datasets/`, onde os scripts de treino do venv já leem.
- **MLflow:** http://localhost:5000. O treino roda no venv; o MLflow roda no Compose ou local. Para os scripts usarem o servidor do Compose, defina antes `$env:MLFLOW_TRACKING_URI="http://localhost:5000"` (PowerShell). Sem a variável, eles usam o `python/mlflow.db` local.

### Primeira vez: popular o MLflow do Compose

O MLflow do Compose começa vazio. Sem este passo, o painel "Modelo em produção" do dashboard mostra "Métricas do modelo indisponíveis". Com os serviços no ar, rode no PC, da raiz, no PowerShell:

```powershell
$env:MLFLOW_TRACKING_URI="http://localhost:5000"
python/.venv/Scripts/python.exe python/treino/registrar_mlflow.py   # YOLO + alias @producao (segundos, sem dataset nem GPU)
```

**Opcional**, para as métricas de teste do YOLO no painel e para os experimentos de Aprendizado de Máquina (com a mesma variável):

```powershell
python/.venv/Scripts/python.exe python/treino/preparar_dataset.py
python/.venv/Scripts/python.exe python/treino/gerar_recortes.py
python/.venv/Scripts/python.exe python/treino/avaliar_contagem.py --modelo python/runs/ovos_yolo26s-2/weights/best.pt   # métricas teste/*
python/.venv/Scripts/python.exe python/treino/treinar_classicos.py   # ~53 min: experimentos am-* e classificador-ovos-hog
```

Rode o `preparar_dataset.py` no PC, e não pela DAG, antes do `avaliar_contagem.py`: o `data.yaml` gerado pela DAG aponta para o caminho de dentro do container. Os recortes da DAG servem para o `treinar_classicos.py`.

## Firmware da câmera (outro repositório)

O firmware da ESP32-CAM fica em **https://github.com/IgorACNC/esp32-camera-contadora** e está incluído aqui como **submódulo**, na pasta `esp32-esp8266/`.

As instruções de compilar e gravar (PlatformIO), a configuração do `secrets.h` e a arquitetura FreeRTOS estão no README de lá.

**Clonar este repositório junto com o submódulo:**

```sh
git clone --recurse-submodules https://github.com/IgorACNC/camera_contadora.git
```

Se você já clonou sem o submódulo:

```sh
git submodule update --init
```

**Atualizar o ponteiro do submódulo** depois de novos commits no repo da câmera:

```sh
git submodule update --remote esp32-esp8266
git add esp32-esp8266
git commit -m "Atualiza firmware da câmera"
git push
```

## MQTT

| Tópico | Direção | Conteúdo |
|--------|---------|----------|
| `ovitrampa/cam1/capturar` | PC → câmera | Pedido de foto (qualquer payload) |
| `ovitrampa/cam1/foto` | câmera → PC | JPEG binário |
| `ovitrampa/cam1/contagem` | serviço → dashboard | Resultado da contagem em JSON (ver `applications/contador/README.md`) |
| `ovitrampa/servico/status` | serviço → dashboard | `online` / `offline`, retido (Last Will) |

- **Broker:** Mosquitto no PC. Ele precisa aceitar conexões da rede local:
  ```
  listener 1883
  allow_anonymous true
  ```
- **Rede:** a ESP32-CAM e o PC precisam estar na **mesma rede Wi-Fi**, e ela precisa ser de 2.4 GHz.
- **Firewall:** se a câmera não conectar (`state=-2` no Serial), libere a porta 1883 de entrada no firewall do Windows.

## Capturar uma foto em Python

**1. Criar o ambiente** (uma vez só, na raiz do projeto):

```powershell
python -m venv python/.venv
python/.venv/Scripts/python.exe -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cu126
python/.venv/Scripts/python.exe -m pip install -r python/requirements-treino.txt
```

O PyTorch com CUDA é instalado à parte, na primeira linha de instalação. O `requirements-treino.txt` traz a `ultralytics` e o `paho-mqtt`.

**2. Pedir uma foto:**

```powershell
python/.venv/Scripts/python.exe python/captura_mqtt.py
```

- Por padrão, o script usa o broker em `localhost`. Use `--host <IP>` se o broker estiver em outra máquina.
- A foto é salva em `capturas/foto_AAAAMMDD_HHMMSS.jpg`.
- Se nenhuma foto chegar em 15 s, o script mostra uma mensagem de timeout.

**Alternativa via HTTP:** o firmware também serve `http://<IP da câmera>/capture`, que devolve uma foto JPEG direto no navegador. O IP aparece no Serial Monitor da câmera.

## Dashboard (tempo real)

Página web que dispara as capturas e mostra as métricas ao vivo: contagem e foto anotada, etapas da captura (pedido → contando → pronto), status do MQTT, da câmera e do contador, tempos de captura e inferência, gráficos e histórico.

- **Contador:** o dashboard **não roda o YOLO**. Quem conta é o `applications/contador/servico_contagem.py`, que **precisa estar rodando**. O dashboard só pede a foto e recebe o JSON em `ovitrampa/cam1/contagem`. A pílula "Contador online/offline" vem do tópico `ovitrampa/servico/status`.
- **Backend:** `python/servidor_dashboard.py` (FastAPI). Mantém a conexão MQTT aberta e manda eventos ao navegador por WebSocket. O histórico fica em `capturas/dashboard.db` (SQLite).
- **Frontend:** `dashboard-web/` (React + Vite + Recharts).
- **Disparo:** botão "Capturar agora" e captura automática a cada N minutos, configurável na própria página. O limiar de confiança é o do serviço e só é exibido.
- **Painel "Modelo em produção":** mostra as métricas de teste do modelo em produção (`contador-ovos-aedes@producao`: mAP50, precisão, recall, MAE e limiar) e a comparação com o classificador clássico (`classificador-ovos-hog`), lidas do MLflow em `MLFLOW_TRACKING_URI`. No Docker, a variável já aponta para o serviço `mlflow`. Sem ela, ou com o MLflow fora do ar, o painel mostra "Métricas do modelo indisponíveis" e o resto continua funcionando.
- **Origem "externa":** toda contagem publicada pelo serviço entra no histórico. As que não foram pedidas pelo dashboard (por exemplo, uma foto pedida pelo `captura_mqtt.py` ou enviada pelo `enviar_imagem.py`) aparecem com origem **externa**.

**Instalar (uma vez só):**

```powershell
python/.venv/Scripts/python.exe -m pip install -r python/requirements-dashboard.txt
cd dashboard-web; npm install; npm run build; cd ..
```

**Rodar** (da raiz do projeto):

```
# Terminal 1 — contador (obrigatório)
python\.venv\Scripts\python.exe applications\contador\servico_contagem.py
# Terminal 2 — dashboard (abrir http://localhost:8000)
python\.venv\Scripts\python.exe python\servidor_dashboard.py            # com a câmera
python\.venv\Scripts\python.exe python\servidor_dashboard.py --simular  # sem câmera
```

Abra **http://localhost:8000**. Opções:

| Opção | O que faz |
|-------|-----------|
| `--mqtt-host <IP>` / `--mqtt-port` | Broker MQTT (padrão `localhost:1883`) |
| `--simular` | Sem câmera: em vez de pedir à câmera, publica uma foto de teste do dataset em `ovitrampa/cam1/foto`. Precisa do `servico_contagem.py` rodando, que conta igual ao fluxo real |
| `--host 0.0.0.0` | Deixa abrir o dashboard de outro computador ou celular na mesma rede |

### API de inferência

O dashboard também é a API do projeto. A inferência é feita pelo serviço de contagem (YOLO26s): a imagem enviada é publicada em `ovitrampa/cam1/foto`, e a resposta é a contagem que ele devolve via MQTT. Cada inferência entra no histórico com origem `api` e aparece ao vivo no dashboard.

```sh
curl -F "imagem=@foto.jpg" http://localhost:8000/api/inferir
```

No PowerShell, use `curl.exe` (o `curl` de lá é outro comando): `curl.exe -F "imagem=@foto.jpg" http://localhost:8000/api/inferir`.

| Rota | O que faz |
|------|-----------|
| `POST /api/inferir` | Recebe a imagem (campo `imagem`, JPEG ou PNG, até 10 MB) e devolve o registro da captura (`ovos`, `conf_media`, `tempo_inferencia_ms`...) e `url_anotada`, o caminho da foto com as caixas |
| `GET /api/capturas?limite=N` | Histórico de capturas e inferências, da mais recente para a mais antiga |
| `GET /api/modelo` | Métricas de teste dos modelos registrados no MLflow (cache de 60 s) |

Erros do `POST /api/inferir`:
- **400:** arquivo vazio;
- **409:** já há uma captura em andamento;
- **413:** imagem maior que 10 MB;
- **415:** não é JPEG nem PNG;
- **503:** broker ou serviço de contagem offline, ou sem resposta em 30 s.

A documentação interativa (Swagger) fica em **http://localhost:8000/docs**.

### Enviar relatório PDF por e-mail

No fim da página do dashboard, escolha um dos destinatários autorizados e clique em **Gerar e enviar PDF**. O anexo contém um resumo das capturas e uma tabela com até 5.000 registros do histórico SQLite.

A configuração fica no arquivo `.env` da raiz, que está fora do git porque tem senha. Copie o `.env.example` para `.env` e preencha (no Gmail, use uma senha de app, não a senha normal da conta):

```ini
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=seu.email@gmail.com
SMTP_PASSWORD=sua-senha-de-app
SMTP_FROM=
RELATORIO_DESTINOS=pessoa1@exemplo.com,pessoa2@exemplo.com
```

- **Destinatários:** a página só envia para os e-mails de `RELATORIO_DESTINOS`, separados por vírgula. Qualquer outro endereço é recusado (403). Sem nenhum, o envio fica desativado.
- **Mudanças:** o `.env` é lido ao iniciar o servidor. Para mudar a lista ou o SMTP, reinicie o `servidor_dashboard.py`.
- **Limite:** 1 envio por minuto no servidor todo.
- **`$env:` no terminal:** continua funcionando e tem prioridade sobre o `.env`.
- **Outros provedores:** use o host e a porta SMTP com STARTTLS do provedor. `SMTP_FROM` pode ficar vazio se o remetente for o `SMTP_USER`. Sem SMTP configurado, a página avisa e desabilita o botão.


**Desenvolvendo o frontend:** com o backend rodando, `cd dashboard-web; npm run dev` abre em http://localhost:5173 com recarga automática. API e WebSocket são repassados para a porta 8000.

## Modelo YOLO (contagem)

- **Modelo:** **YOLO26s**, com uma única classe, **"ovo"**. As classes originais aegypti e albopictus foram unidas.
- **`max_det`:** a validação e a predição usam sempre `max_det=1000`, porque há imagens com mais de 500 ovos e o padrão de 300 cortaria a contagem.

Todos os comandos rodam a partir da raiz, com `python/.venv/Scripts/python.exe`:

| Script | O que faz |
|--------|-----------|
| `python/treino/preparar_dataset.py` | Extrai o zip do dataset e gera `python/datasets/ovos/` com a classe única e o `data.yaml`. Também tira do treino as imagens que vêm da mesma foto original de uma imagem de validação ou teste. |
| `python/treino/treinar.py` | Treina o YOLO26s (150 épocas, patience 30). Opções: `--batch` (padrão 8), `--workers` (padrão 2) e `--retomar <last.pt>`, que continua um treino interrompido, inclusive em outra máquina. |
| `python/treino/avaliar_contagem.py` | Imprime mAP50, mAP50-95, precisão e recall no teste. Escolhe na validação o limiar de confiança de menor erro de contagem (MAE) e mede o MAE no teste. Salva o limiar em `weights/conf_contagem.txt`. |
| `python/treino/gerar_recortes.py` | Gera o dataset de recortes 32×32 "ovo" × "não-ovo" para os modelos clássicos, em `python/datasets/recortes/{train,valid,test}.npz` (rodar depois do `preparar_dataset.py`). Também traz `extrair_hog`, que extrai as 324 features HOG de cada recorte. |
| `python/treino/treinar_classicos.py` | Treina e compara os modelos clássicos sobre o HOG dos recortes: baseline (Regressão Logística), KNN, Random Forest e MLP, com CV de 5 folds agrupada por foto e otimização com Optuna. Escolhe o melhor pela CV, avalia uma vez no teste e registra no MLflow. Leva ~53 min na CPU. Saídas em `python/runs/classicos/`. Rodar depois do `gerar_recortes.py`: `python/.venv/Scripts/python.exe python/treino/treinar_classicos.py`. |
| `python/treino/registrar_mlflow.py` | Importa no MLflow um treino já feito (padrão: `ovos_yolo26s-2`) e registra o modelo com o alias `producao`. Veja [MLflow](#mlflow-rastreamento-de-experimentos-e-registro-do-modelo). |
| `python/contar_ovos.py <imagens...>` | Mostra "N ovos" por imagem e salva as imagens anotadas em `capturas/anotadas/`. Opções: `--modelo` (caminho ou `models:/...` do MLflow) e `--conf`. |

O modelo final (`python/runs/ovos_yolo26s-2/weights/best.pt` + `conf_contagem.txt`) está versionado. O `last.pt` e os demais pesos ficam fora do git.

Avaliação completa do modelo (detecção, contagem, erro por densidade e gráficos): [`docs/avaliacao_modelo.md`](docs/avaliacao_modelo.md), gerada por `python/treino/analisar_contagem.py`.

### MLflow (rastreamento de experimentos e registro do modelo)

O treino, a avaliação e o modelo ficam registrados no **MLflow** (`python/rastreio_mlflow.py`). O `mlflow` vem no `requirements-treino.txt`.

- **Onde fica:** por padrão, num banco local `python/mlflow.db` (SQLite), com os arquivos em `python/mlruns/`. Os dois ficam fora do git. Para usar um servidor MLflow, defina `$env:MLFLOW_TRACKING_URI` (ex.: `http://localhost:5000`). `$env:MLFLOW_EXPERIMENT_NAME` troca o experimento (padrão `contagem-ovos-aedes`).
- **Treino** (`treinar.py`): cada treino vira uma run com todos os argumentos, as perdas, a mAP, a precisão, o recall e o learning rate por época (ao vivo), os gráficos e o `best.pt`. O id da run fica em `runs/<treino>/mlflow_run_id.txt`, então o `--retomar` continua na mesma run. Use `--nome-run` para dar um nome, ou `--sem-mlflow` para desligar.
- **Avaliação** (`avaliar_contagem.py`): grava na run do treino as métricas do teste (`teste/mAP50`, `teste/mae_contagem`...), a curva MAE x limiar da validação e o limiar escolhido. Com `--registrar`, publica o modelo; com `--alias producao`, também move o alias para essa versão.
- **Modelo registrado:** `contador-ovos-aedes`, no formato pyfunc. Leva o `best.pt` e o `conf_contagem.txt`. Recebe um DataFrame com a coluna `imagem` (caminho) e devolve `ovos` e `conf_media`.
- **Modelos clássicos** (`treinar_classicos.py`): os experimentos `am-baseline`, `am-comparacao` e `am-otimizacao` (uma run aninhada por tentativa do Optuna) guardam métricas de CV, de validação e as matrizes de confusão. O vencedor fica registrado como `classificador-ovos-hog`.

**Registrar o modelo que já vem no repositório** (não precisa de dataset nem de GPU):

```powershell
python/.venv/Scripts/python.exe python/treino/registrar_mlflow.py   # importa ovos_yolo26s-2 e cria a versão @producao
```

**Servidor do Compose:** o serviço `mlflow` do `docker-compose.yml` guarda as runs e o Model Registry no Postgres e os artefatos no volume `mlflow-artefatos`. Para usá-lo, defina `MLFLOW_TRACKING_URI=http://localhost:5000` (ver [Rodar com Docker](#rodar-com-docker)).

**Abrir a interface do MLflow local** (http://localhost:5000; pare o serviço `mlflow` do Compose antes, porque a porta é a mesma):

```powershell
python/.venv/Scripts/mlflow.exe ui --backend-store-uri sqlite:///python/mlflow.db
```

**Usar a versão registrada** no serviço de contagem ou no `contar_ovos.py`. O modelo é baixado do MLflow, e o limiar vem junto:

```powershell
python/.venv/Scripts/python.exe applications/contador/servico_contagem.py --modelo models:/contador-ovos-aedes@producao
```

Ciclo para um modelo novo: `treinar.py` → `avaliar_contagem.py --modelo <best.pt> --alias producao` → reiniciar o serviço com `--modelo models:/contador-ovos-aedes@producao`.

## Dataset e licença

Dataset **Roboflow "aedes eggs v6"** (mosquito-eggs / aedes-eggs-mntab, versão 6), licença **CC BY 4.0**, com atribuição obrigatória:
https://universe.roboflow.com/mosquito-eggs/aedes-eggs-mntab/dataset/6

## Estrutura de pastas

| Caminho | Conteúdo |
|---------|----------|
| `esp32-esp8266/` | Submódulo com o firmware da ESP32-CAM (PlatformIO + FreeRTOS) |
| `python/` | Scripts de captura (`captura_mqtt.py`), contagem (`contar_ovos.py`) e treino (`treino/`), além do zip do dataset |
| `python/treino/gerar_recortes.py` | Dataset de recortes "ovo" × "não-ovo" + features HOG para os modelos clássicos |
| `reports/` | Relatório de Aprendizado de Máquina (modelo SBC), em PDF e `.docx` |
| `dags/` | DAG do Airflow (`pipeline_dados.py`): ingestão, preparação e disponibilização dos dados para treino |
| `docker/postgres/` | `init.sql`: cria os bancos `mlflow` e `dados` na primeira subida do Postgres |
| `notebooks/` | EDA e experimentos (`01_eda.ipynb`: análise exploratória e preparação dos dados; `02_modelagem.ipynb`: validação, comparação e otimização dos modelos clássicos e comparação com o YOLO; ambos executados com as saídas) |
| `applications/README.md` | Índice das aplicações (backend, frontend e contador) |
| `applications/contador/` | Serviço de contagem via MQTT (`servico_contagem.py`) e script de teste (`enviar_imagem.py`) |
| `python/dashboard/` | Backend do dashboard (API, WebSocket, cliente MQTT, SQLite) |
| `dashboard-web/` | Frontend React do dashboard |
| `capturas/` | Fotos capturadas e anotadas (fora do git) |
| `docs/` | Relatórios do projeto e resultados do modelo |
| `schematics/` | Esquemático do hardware (ESP32-CAM AI Thinker + ESP32-CAM-MB) |
| `Projeto-Embarcados_CesarSchool-CSBC.pdf` | Enunciado da disciplina |
