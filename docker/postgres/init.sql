-- Roda só na primeira subida do Postgres (volume vazio).
-- O banco "airflow" vem do POSTGRES_DB; aqui ficam os outros dois:
--   mlflow: tracking e Model Registry do servidor MLflow;
--   dados:  capturas do dashboard ingeridas pela DAG pipeline_dados.
CREATE DATABASE mlflow;
CREATE DATABASE dados;
