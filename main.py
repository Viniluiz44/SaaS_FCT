from pathlib import Path
import pandas as pd
import streamlit as st

from app.storage import PlanilhaStorage
from app.business_logic import (
    adicionar_requisicao,
    clonar_contratos_para_mes,
    consolidar_fct_mensal,
    gerar_provisao_requisicao,
    mes_esta_fechado,
    registrar_nf_e_estorno,
)

st.set_page_config(page_title="SaaS Controle de Custos (Estudo)", layout="wide")

BASE_FILE = Path(__file__).parent / "data" / "base_saas_fct.xlsx"
storage = PlanilhaStorage(BASE_FILE)

if "db" not in st.session_state:
    st.session_state.db = storage.carregar_tudo()

db = st.session_state.db
df_linhas = db["linhas_custo"]
df_plan = db["planejamento_mensal"]
df_req = db["base_requisicoes"]
df_mov = db["movimentacoes_real"]
df_fech = db["fechamentos"]

st.title("Controle de Custos FCT + Requisições + Provisão & Estorno (Estudo)")
st.caption(f"Persistência tabular em Excel: `{BASE_FILE.name}` (sem banco SQL)")

# Barra lateral de filtros e salvamento
with st.sidebar:
    st.header("Filtros & Governança")
    centros_disp = ["TODOS"] + sorted([c for c in df_linhas["centro"].dropna().unique() if str(c).strip() and str(c) != "-"])
    centro_sel = st.selectbox("Centro de Custo", centros_disp)
    mes_sel = st.selectbox("Mês de referência", list(range(1, 13)), index=9)  # Outubro por padrão

    st.divider()
    if st.button("Salvar alterações no Excel", type="primary", use_container_width=True):
        storage.salvar_tudo(db)
        st.success("Base salva com sucesso em data/base_saas_fct.xlsx!")

    if st.button("Recarregar do Excel", use_container_width=True):
        st.session_state.db = storage.carregar_tudo()
        st.rerun()

# Consolidado geral
df_cons = consolidar_fct_mensal(df_linhas, df_plan, df_mov, df_req, ano=2026)
if centro_sel != "TODOS":
    df_cons_view = df_cons[df_cons["centro"] == centro_sel].copy()
else:
    df_cons_view = df_cons.copy()

df_mes = df_cons_view[df_cons_view["mes"] == mes_sel]
tot_budget = df_mes["budget"].sum()
tot_fct = df_mes["forecast"].sum()
tot_fct_req = df_mes["forecast_efetivo"].sum()
tot_real = df_mes["real"].sum()

c1, c2, c3, c4 = st.columns(4)
c1.metric(f"Budget (Mês {mes_sel:02d})", f"R$ {tot_budget:,.2f}")
c2.metric(f"Forecast Base (Mês {mes_sel:02d})", f"R$ {tot_fct:,.2f}")
c3.metric(f"Forecast + Req. Pendentes", f"R$ {tot_fct_req:,.2f}")
c4.metric(f"Real Acumulado no Mês", f"R$ {tot_real:,.2f}")

tab1, tab2, tab3, tab4 = st.tabs([
    "1. Visão FCT & Ajuste Manual",
    "2. Requisições (Contrato / Esporádico)",
    "3. Provisão, NF & Estorno (PO)",
    "4. Fechamento de Mês",
])

with tab1:
    st.subheader("Edição de Forecast / Budget por linha e mês")
    st.info(
        "Regra de governança: economia não utilizada no Forecast não é reprojetada automaticamente para o mês seguinte. "
        "Em caso de desvio/aumento, preencha o motivo."
    )
    if not df_linhas.empty:
        linhas_filtro = df_linhas if centro_sel == "TODOS" else df_linhas[df_linhas["centro"] == centro_sel]
        opcoes_lin = {
            f"{r['linha_id']} | {r['cd']} | {r['conta']} | {r['descricao'][:45]}": r["linha_id"]
            for _, r in linhas_filtro.iterrows()
        }
        if opcoes_lin:
            escolha_label = st.selectbox("Selecione a linha de custo", list(opcoes_lin.keys()))
            lin_id_sel = opcoes_lin[escolha_label]
            linha_info = df_linhas[df_linhas["linha_id"] == lin_id_sel].iloc[0]

            sub_plan = df_plan[df_plan["linha_id"] == lin_id_sel].sort_values("mes").copy()
            edited_plan = st.data_editor(
                sub_plan[["mes", "budget", "forecast", "motivo_desvio_fct"]],
                num_rows="fixed",
                use_container_width=True,
                key=f"editor_plan_{lin_id_sel}",
            )
            if st.button("Aplicar ajustes mensais da linha"):
                for _, erow in edited_plan.iterrows():
                    m_val = int(erow["mes"])
                    if mes_esta_fechado(df_fech, linha_info["centro"], 2026, m_val):
                        st.warning(f"Mês {m_val:02d}/2026 está FECHADO para {linha_info['centro']}; alteração ignorada.")
                        continue
                    mask_p = (df_plan["linha_id"] == lin_id_sel) & (df_plan["mes"] == m_val)
                    st.session_state.db["planejamento_mensal"].loc[mask_p, "forecast"] = float(erow["forecast"])
                    st.session_state.db["planejamento_mensal"].loc[mask_p, "motivo_desvio_fct"] = str(erow["motivo_desvio_fct"] or "")
                st.success("Planejamento mensal atualizado na memória. Clique em 'Salvar alterações no Excel' na barra lateral para persistir.")

with tab2:
    st.subheader("Contratos recorrentes e despesas esporádicas (base_requisicoes)")
    col_a, col_b = st.columns([1.2, 1])

    with col_a:
        st.markdown("**Clonar contratos de um mês para o próximo (recorrência mensal)**")
        cc1, cc2, cc3 = st.columns(3)
        m_orig = cc1.selectbox("Mês origem", list(range(1, 13)), index=8, key="clone_m_orig")
        m_dest = cc2.selectbox("Mês destino", list(range(1, 13)), index=9, key="clone_m_dest")
        cd_clone = cc3.selectbox("CD", ["TODOS", "CDJ", "CDW", "CDA", "CDC", "CDR", "CDN"], key="clone_cd")
        if st.button("Clonar Contratos"):
            df_req_new, qtd_clonada = clonar_contratos_para_mes(
                st.session_state.db["base_requisicoes"], 2026, m_orig, 2026, m_dest, cd_clone
            )
            st.session_state.db["base_requisicoes"] = df_req_new
            st.success(f"{qtd_clonada} contrato(s) clonado(s) para o mês {m_dest:02d}/2026.")

    with col_b:
        st.markdown("**Nova requisição (CONTRATO ou DESPESA esporádica)**")
        with st.form("form_nova_req", clear_on_submit=True):
            f1, f2 = st.columns(2)
            tipo_srv = f1.selectbox("Tipo de Serviço", ["DESPESA", "CONTRATO"])
            cd_req = f2.selectbox("CD", ["CDJ", "CDW", "CDA", "CDC", "CDR", "CDN"])
            f3, f4 = st.columns(2)
            conta_req = f3.text_input("Conta", value="411459")
            cc_req = f4.text_input("Centro de Custo", value="11918303")
            forn_req = st.text_input("Fornecedor", placeholder="Ex.: KNAPP, NORTEL...")
            desc_req = st.text_input("Descrição do Serviço / Item", placeholder="Ex.: SPARE PARTS / MANUTENÇÃO...")
            f5, f6, f7 = st.columns(3)
            valor_req = f5.number_input("Valor (R$)", min_value=0.0, step=100.0)
            mes_comp_req = f6.selectbox("Mês Competência", list(range(1, 13)), index=9)
            num_req_inp = f7.text_input("Nº Requisição / PO", placeholder="Ex.: 67495")
            obs_req = st.text_input("Observação", placeholder="Ex.: Esporádico ajustado no Forecast")
            submitted = st.form_submit_button("Adicionar Requisição")
            if submitted:
                cod_agrup = f"{conta_req.strip()}{cc_req.strip()}"
                st.session_state.db["base_requisicoes"], rid = adicionar_requisicao(
                    st.session_state.db["base_requisicoes"],
                    {
                        "cod_agrupador": cod_agrup,
                        "cd": cd_req,
                        "centro_custo": cc_req,
                        "conta": conta_req,
                        "tipo_servico": tipo_srv,
                        "fornecedor": forn_req or "-",
                        "descricao": desc_req or "-",
                        "valor": valor_req,
                        "ano_competencia": 2026,
                        "mes_competencia": mes_comp_req,
                        "numero_requisicao": num_req_inp,
                        "nf_recebida": 0,
                        "observacao": obs_req,
                    },
                )
                st.success(f"Requisição {rid} adicionada!")

    req_view = st.session_state.db["base_requisicoes"]
    if cd_clone != "TODOS" and centro_sel == "TODOS":
        pass
    st.dataframe(req_view.tail(50), use_container_width=True)

with tab3:
    st.subheader("Ciclo de Provisão, Nota Fiscal e Estorno (com variações)")
    st.markdown(
        "Quando um pedido (ex.: `67495`) não entra no mês da verba prevista, lance **Provisão**. "
        "Quando entrar no SAP, registre a **NF (+)** e o **Estorno (-)** — o sistema calcula a variação líquida (a maior, a menor ou zerada)."
    )

    req_atual = st.session_state.db["base_requisicoes"]
    pendentes = req_atual[pd.to_numeric(req_atual["nf_recebida"], errors="coerce").fillna(0) == 0].copy()

    if not pendentes.empty and not df_linhas.empty:
        pendentes["label"] = (
            pendentes["req_id"].astype(str)
            + " | PO: "
            + pendentes["numero_requisicao"].astype(str)
            + " | "
            + pendentes["cd"].astype(str)
            + " | "
            + pendentes["fornecedor"].astype(str)
            + " | R$ "
            + pendentes["valor"].astype(str)
            + " | "
            + pendentes["descricao"].astype(str).str[:35]
        )
        req_escolhida = st.selectbox("Selecione uma requisição pendente de NF", pendentes["label"].tolist())
        req_id_sel = req_escolhida.split(" | ")[0].strip()
        row_req = req_atual[req_atual["req_id"] == req_id_sel].iloc[0]

        lin_map = {
            f"{r['linha_id']} | {r['cd']} | {r['conta']} | {r['descricao'][:40]}": r["linha_id"]
            for _, r in df_linhas.iterrows()
        }
        lin_destino_label = st.selectbox("Linha FCT de destino do lançamento", list(lin_map.keys()))
        lin_destino_id = lin_map[lin_destino_label]

        col_p1, col_p2 = st.columns(2)

        with col_p1:
            st.markdown("### A) Subir Provisão (pedido não entrou no mês)")
            mes_prov = st.selectbox("Mês de lançamento da Provisão", list(range(1, 13)), index=8, key="mes_prov")
            if st.button("Lançar Provisão no Valor do Pedido"):
                req_u, mov_u, msg_p = gerar_provisao_requisicao(
                    st.session_state.db["base_requisicoes"],
                    st.session_state.db["movimentacoes_real"],
                    req_id=req_id_sel,
                    linha_id=lin_destino_id,
                    mes_lancamento=mes_prov,
                )
                st.session_state.db["base_requisicoes"] = req_u
                st.session_state.db["movimentacoes_real"] = mov_u
                st.success(msg_p)

        with col_p2:
            st.markdown("### B) Entrada NF (+) e Estorno (-) com variação")
            mes_nf = st.selectbox("Mês de entrada no SAP", list(range(1, 13)), index=9, key="mes_nf")
            val_nf_inp = st.number_input("Valor da Nota Fiscal (+)", min_value=0.0, value=float(row_req["valor"] or 0.0), step=50.0)
            val_est_inp = st.number_input("Valor do Estorno da Provisão (informe positivo; sistema aplica sinal negativo)", min_value=0.0, value=float(row_req["valor"] or 0.0), step=50.0)
            num_doc_inp = st.text_input("Nº DOC / NF SAP", placeholder="Ex.: NF-99812")
            motivo_var_inp = st.text_input("Motivo de variação (se NF ≠ Estorno)", placeholder="Ex.: Reajuste / frete / desconto")
            if st.button("Registrar NF e Estorno"):
                req_u, mov_u, res_nf = registrar_nf_e_estorno(
                    st.session_state.db["base_requisicoes"],
                    st.session_state.db["movimentacoes_real"],
                    req_id=req_id_sel,
                    linha_id=lin_destino_id,
                    valor_nf=val_nf_inp,
                    valor_estorno=val_est_inp,
                    numero_doc=num_doc_inp,
                    mes_lancamento=mes_nf,
                    motivo_variacao=motivo_var_inp,
                )
                st.session_state.db["base_requisicoes"] = req_u
                st.session_state.db["movimentacoes_real"] = mov_u
                if res_nf.get("ok"):
                    st.success(
                        f"Registrado! NF: +R$ {res_nf['nf']:,.2f} | Estorno: -R$ {abs(res_nf['estorno']):,.2f} | "
                        f"Variação líquida: R$ {res_nf['variacao_liquida']:,.2f} ({res_nf['status_var']})"
                    )

    st.markdown("### Histórico recente de movimentações (`PROVISAO`, `NOTA_FISCAL`, `ESTORNO`, `REAL_SAP`)")
    st.dataframe(st.session_state.db["movimentacoes_real"].tail(40), use_container_width=True)

with tab4:
    st.subheader("Controle de Fechamento Mensal por Centro de Custo")
    fech_edit = st.data_editor(
        st.session_state.db["fechamentos"],
        num_rows="fixed",
        use_container_width=True,
        key="editor_fechamentos",
    )
    if st.button("Atualizar status de fechamentos"):
        st.session_state.db["fechamentos"] = fech_edit
        st.success("Status de fechamentos atualizado.")
