# Aplicações

| Caminho | Aplicação |
|---------|-----------|
| [`contador/`](contador/README.md) | Serviço de contagem YOLO via MQTT |
| [`../python/dashboard/`](../python/dashboard/) + [`../python/servidor_dashboard.py`](../python/servidor_dashboard.py) | Backend do dashboard (FastAPI, WebSocket, SQLite, e-mail) |
| [`../dashboard-web/`](../dashboard-web/) | Frontend (React + Vite + Recharts) |

O backend e o frontend do dashboard ficam fora desta pasta porque o Dockerfile e os imports Python usam esses caminhos.

Para subir tudo, veja [Como rodar tudo](../README.md#como-rodar-tudo) no README principal.
