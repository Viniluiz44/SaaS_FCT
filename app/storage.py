from pathlib import Path
import pandas as pd

SHEETS = [
    "linhas_custo",
    "planejamento_mensal",
    "base_requisicoes",
    "movimentacoes_real",
    "fechamentos",
]


class PlanilhaStorage:
    """Armazena e carrega as 5 tabelas do SaaS diretamente em um arquivo .xlsx."""

    def __init__(self, excel_path: str | Path):
        self.excel_path = Path(excel_path)
        self.excel_path.parent.mkdir(parents=True, exist_ok=True)

    def carregar_tudo(self) -> dict[str, pd.DataFrame]:
        if not self.excel_path.exists():
            return {
                "linhas_custo": pd.DataFrame(columns=[
                    "linha_id", "cod_agrupador", "cd", "centro", "conta",
                    "grupo", "subgrupo", "fornecedor", "descricao", "qtd_equip",
                    "tipo_padrao", "nova_forecast", "justificativa", "ativo"
                ]),
                "planejamento_mensal": pd.DataFrame(columns=[
                    "linha_id", "ano", "mes", "budget", "forecast", "motivo_desvio_fct"
                ]),
                "base_requisicoes": pd.DataFrame(columns=[
                    "req_id", "cod_agrupador", "cd", "centro_custo", "conta",
                    "grupo", "subgrupo", "tipo_servico", "fornecedor", "descricao",
                    "valor", "ano_competencia", "mes_competencia", "numero_requisicao",
                    "nf_recebida", "numero_doc", "status_provisao", "observacao"
                ]),
                "movimentacoes_real": pd.DataFrame(columns=[
                    "mov_id", "linha_id", "numero_po", "tipo",
                    "ano_competencia", "mes_competencia", "ano_lancamento", "mes_lancamento",
                    "valor", "observacao"
                ]),
                "fechamentos": pd.DataFrame(columns=["ano", "mes", "centro", "status"]),
            }

        data: dict[str, pd.DataFrame] = {}
        xl = pd.ExcelFile(self.excel_path)
        for sheet in SHEETS:
            if sheet in xl.sheet_names:
                data[sheet] = pd.read_excel(self.excel_path, sheet_name=sheet)
            else:
                data[sheet] = pd.DataFrame()
        return data

    def salvar_tudo(self, data: dict[str, pd.DataFrame]) -> None:
        with pd.ExcelWriter(self.excel_path, engine="openpyxl") as writer:
            for sheet in SHEETS:
                df = data.get(sheet, pd.DataFrame())
                df.to_excel(writer, sheet_name=sheet, index=False)
