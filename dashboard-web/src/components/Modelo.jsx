import { useEffect, useState } from "react";
import { Kpi } from "./Kpis.jsx";

const ATUALIZAR_MS = 5 * 60 * 1000;
const fmtDec = (x, casas = 3) =>
  x == null ? "—" : x.toLocaleString("pt-BR", { minimumFractionDigits: casas, maximumFractionDigits: casas });

export default function Modelo() {
  const [modelo, setModelo] = useState(null);

  useEffect(() => {
    const buscar = () =>
      fetch("/api/modelo")
        .then((r) => r.json())
        .then(setModelo)
        .catch(() => setModelo({ disponivel: false }));
    buscar();
    const id = setInterval(buscar, ATUALIZAR_MS);
    return () => clearInterval(id);
  }, []);

  if (!modelo) return null;
  if (!modelo.disponivel) {
    return <p className="vazio">Métricas do modelo indisponíveis (MLflow fora do ar ou não configurado).</p>;
  }

  const { producao, classico } = modelo;
  const m = producao.metricas;
  const c = classico?.metricas;
  return (
    <section className="card">
      <h2>
        Modelo em produção
        <span className="etiqueta">
          {producao.nome} v{producao.versao} · YOLO26s · métricas no conjunto de teste
        </span>
      </h2>
      <div className="kpis">
        <Kpi destaque rotulo="mAP50" valor={fmtDec(m["teste/mAP50"])} detalhe={`mAP50-95 ${fmtDec(m["teste/mAP50-95"])}`} />
        <Kpi rotulo="Precisão" valor={fmtDec(m["teste/precisao"])} detalhe="detecções corretas" />
        <Kpi rotulo="Recall" valor={fmtDec(m["teste/recall"])} detalhe="ovos encontrados" />
        <Kpi
          rotulo="Erro de contagem (MAE)"
          valor={fmtDec(m["teste/mae_contagem"], 2)}
          detalhe="ovos por imagem"
        />
        <Kpi rotulo="Limiar de confiança" valor={fmtDec(m.conf_contagem, 2)} detalhe="escolhido na validação" />
      </div>
      {c && (
        <p className="vazio modelo-comparacao">
          Comparação (AM): MLP + HOG — F1 {fmtDec(c.teste_f1)} · precisão {fmtDec(c.teste_precision)} · recall{" "}
          {fmtDec(c.teste_recall)} no teste de recortes ({classico.nome} v{classico.versao})
        </p>
      )}
    </section>
  );
}
