import pandas as pd


def mes_esta_fechado(df_fech: pd.DataFrame, centro: str, ano: int, mes: int) -> bool:
    if df_fech.empty:
        return False
    mask = (
        (df_fech["centro"].astype(str) == str(centro))
        & (pd.to_numeric(df_fech["ano"], errors="coerce") == int(ano))
        & (pd.to_numeric(df_fech["mes"], errors="coerce") == int(mes))
        & (df_fech["status"].astype(str).str.upper() == "FECHADO")
    )
    return bool(mask.any())


def adicionar_requisicao(
    df_req: pd.DataFrame,
    payload: dict,
) -> tuple[pd.DataFrame, str]:
    """Adiciona requisição (CONTRATO ou DESPESA) na base_requisicoes."""
    next_num = len(df_req) + 1
    req_id = f"REQ-{next_num:04d}"
    novo = {
        "req_id": req_id,
        "cod_agrupador": str(payload.get("cod_agrupador", "")).strip(),
        "cd": str(payload.get("cd", "")).strip(),
        "centro_custo": str(payload.get("centro_custo", "")).strip(),
        "conta": str(payload.get("conta", "")).strip(),
        "grupo": str(payload.get("grupo", "Manutenção")).strip(),
        "subgrupo": str(payload.get("subgrupo", "")).strip(),
        "tipo_servico": str(payload.get("tipo_servico", "DESPESA")).strip().upper(),
        "fornecedor": str(payload.get("fornecedor", "-")).strip(),
        "descricao": str(payload.get("descricao", "-")).strip(),
        "valor": round(float(payload.get("valor", 0.0)), 2),
        "ano_competencia": int(payload.get("ano_competencia", 2026)),
        "mes_competencia": int(payload.get("mes_competencia", 10)),
        "numero_requisicao": str(payload.get("numero_requisicao", "")).strip(),
        "nf_recebida": int(payload.get("nf_recebida", 0)),
        "numero_doc": str(payload.get("numero_doc", "")).strip(),
        "status_provisao": "NAO_APLICA",
        "observacao": str(payload.get("observacao", "")).strip(),
    }
    df_out = pd.concat([df_req, pd.DataFrame([novo])], ignore_index=True)
    return df_out, req_id


def clonar_contratos_para_mes(
    df_req: pd.DataFrame,
    ano_origem: int,
    mes_origem: int,
    ano_destino: int,
    mes_destino: int,
    cd_filtro: str | None = None,
) -> tuple[pd.DataFrame, int]:
    """Replica requisições do tipo CONTRATO de um mês para outro mês (ex.: repetir mensalidade)."""
    mask = (
        (df_req["tipo_servico"].astype(str).str.upper() == "CONTRATO")
        & (pd.to_numeric(df_req["ano_competencia"], errors="coerce") == int(ano_origem))
        & (pd.to_numeric(df_req["mes_competencia"], errors="coerce") == int(mes_origem))
    )
    if cd_filtro and cd_filtro != "TODOS":
        mask = mask & (df_req["cd"].astype(str) == str(cd_filtro))

    origem_rows = df_req[mask].copy()
    if origem_rows.empty:
        return df_req, 0

    novas_linhas = []
    base_idx = len(df_req)
    for offset, (_, r) in enumerate(origem_rows.iterrows(), start=1):
        # Evita duplicar exatamente mesma requisição/descrição no mesmo mês destino
        ja_existe = (
            (pd.to_numeric(df_req["ano_competencia"], errors="coerce") == int(ano_destino))
            & (pd.to_numeric(df_req["mes_competencia"], errors="coerce") == int(mes_destino))
            & (df_req["descricao"].astype(str) == str(r["descricao"]))
            & (df_req["fornecedor"].astype(str) == str(r["fornecedor"]))
        ).any()
        if ja_existe:
            continue

        nova = r.to_dict()
        nova["req_id"] = f"REQ-{base_idx + len(novas_linhas) + 1:04d}"
        nova["ano_competencia"] = int(ano_destino)
        nova["mes_competencia"] = int(mes_destino)
        nova["nf_recebida"] = 0
        nova["numero_doc"] = ""
        nova["status_provisao"] = "NAO_APLICA"
        nova["observacao"] = f"Clonado de {mes_origem:02d}/{ano_origem}"
        novas_linhas.append(nova)

    if not novas_linhas:
        return df_req, 0

    df_out = pd.concat([df_req, pd.DataFrame(novas_linhas)], ignore_index=True)
    return df_out, len(novas_linhas)


def gerar_provisao_requisicao(
    df_req: pd.DataFrame,
    df_mov: pd.DataFrame,
    req_id: str,
    linha_id: str,
    mes_lancamento: int,
    ano_lancamento: int = 2026,
) -> tuple[pd.DataFrame, pd.DataFrame, str]:
    """Lança provisão positiva no valor da requisição/PO quando a NF ainda não entrou no mês."""
    idx_list = df_req.index[df_req["req_id"] == req_id].tolist()
    if not idx_list:
        return df_req, df_mov, "Requisição não encontrada."

    idx = idx_list[0]
    row = df_req.loc[idx]
    valor_prov = round(float(row["valor"]), 2)
    num_po = str(row.get("numero_requisicao", "") or "").strip()
    mes_comp = int(row.get("mes_competencia", mes_lancamento))
    ano_comp = int(row.get("ano_competencia", ano_lancamento))

    next_mov = f"MOV-{len(df_mov) + 1:04d}"
    novo_mov = {
        "mov_id": next_mov,
        "linha_id": linha_id,
        "numero_po": num_po,
        "tipo": "PROVISAO",
        "ano_competencia": ano_comp,
        "mes_competencia": mes_comp,
        "ano_lancamento": int(ano_lancamento),
        "mes_lancamento": int(mes_lancamento),
        "valor": valor_prov,
        "observacao": f"Provisão ref. {req_id} / PO {num_po or '-'} ({row['descricao']})",
    }
    df_mov_out = pd.concat([df_mov, pd.DataFrame([novo_mov])], ignore_index=True)
    df_req_out = df_req.copy()
    df_req_out.loc[idx, "status_provisao"] = "PROVISIONADO"
    return df_req_out, df_mov_out, f"Provisão {next_mov} de R$ {valor_prov:,.2f} lançada."


def registrar_nf_e_estorno(
    df_req: pd.DataFrame,
    df_mov: pd.DataFrame,
    req_id: str,
    linha_id: str,
    valor_nf: float,
    valor_estorno: float,
    numero_doc: str,
    mes_lancamento: int,
    ano_lancamento: int = 2026,
    motivo_variacao: str = "",
) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Registra entrada da NF (+) e estorno (-) da provisão, calculando variação líquida."""
    idx_list = df_req.index[df_req["req_id"] == req_id].tolist()
    if not idx_list:
        return df_req, df_mov, {"ok": False, "msg": "Requisição não encontrada."}

    idx = idx_list[0]
    row = df_req.loc[idx]
    num_po = str(row.get("numero_requisicao", "") or "").strip()
    mes_comp = int(row.get("mes_competencia", mes_lancamento))
    ano_comp = int(row.get("ano_competencia", ano_lancamento))

    nf_pos = round(abs(float(valor_nf)), 2)
    est_neg = round(-abs(float(valor_estorno)), 2)
    variacao_liquida = round(nf_pos + est_neg, 2)

    novos_movs = []
    m1 = f"MOV-{len(df_mov) + 1:04d}"
    novos_movs.append({
        "mov_id": m1,
        "linha_id": linha_id,
        "numero_po": num_po,
        "tipo": "NOTA_FISCAL",
        "ano_competencia": ano_comp,
        "mes_competencia": mes_comp,
        "ano_lancamento": int(ano_lancamento),
        "mes_lancamento": int(mes_lancamento),
        "valor": nf_pos,
        "observacao": f"NF/Doc {numero_doc or '-'} ref. PO {num_po or req_id}",
    })

    if abs(est_neg) > 0:
        m2 = f"MOV-{len(df_mov) + 2:04d}"
        obs_est = f"Estorno provisão PO {num_po or req_id} | Var. líquida: R$ {variacao_liquida:,.2f}"
        if motivo_variacao:
            obs_est += f" | Motivo: {motivo_variacao}"
        novos_movs.append({
            "mov_id": m2,
            "linha_id": linha_id,
            "numero_po": num_po,
            "tipo": "ESTORNO",
            "ano_competencia": ano_comp,
            "mes_competencia": mes_comp,
            "ano_lancamento": int(ano_lancamento),
            "mes_lancamento": int(mes_lancamento),
            "valor": est_neg,
            "observacao": obs_est,
        })

    df_mov_out = pd.concat([df_mov, pd.DataFrame(novos_movs)], ignore_index=True)
    df_req_out = df_req.copy()
    df_req_out.loc[idx, "nf_recebida"] = 1
    df_req_out.loc[idx, "numero_doc"] = numero_doc
    df_req_out.loc[idx, "status_provisao"] = "ESTORNADO" if abs(est_neg) > 0 else "CONCILIADO_SEM_ESTORNO"

    if abs(variacao_liquida) < 0.01:
        status_var = "SEM_VARIACAO (FICA ELAS POR ELAS)"
    elif variacao_liquida > 0:
        status_var = "VARIACAO_A_MAIOR"
    else:
        status_var = "VARIACAO_A_MENOR"

    return df_req_out, df_mov_out, {
        "ok": True,
        "nf": nf_pos,
        "estorno": est_neg,
        "variacao_liquida": variacao_liquida,
        "status_var": status_var,
    }


def consolidar_fct_mensal(
    df_linhas: pd.DataFrame,
    df_plan: pd.DataFrame,
    df_mov: pd.DataFrame,
    df_req: pd.DataFrame,
    ano: int = 2026,
) -> pd.DataFrame:
    """Consolida Budget, Forecast ajustado, Forecast com Requisições Pendentes e Real por linha/mês."""
    plan_f = df_plan[pd.to_numeric(df_plan["ano"], errors="coerce") == int(ano)].copy()
    plan_f["budget"] = pd.to_numeric(plan_f["budget"], errors="coerce").fillna(0.0)
    plan_f["forecast"] = pd.to_numeric(plan_f["forecast"], errors="coerce").fillna(0.0)

    if not df_mov.empty:
        mov_f = df_mov[pd.to_numeric(df_mov["ano_lancamento"], errors="coerce") == int(ano)].copy()
        mov_f["valor"] = pd.to_numeric(mov_f["valor"], errors="coerce").fillna(0.0)
        real_grp = (
            mov_f.groupby(["linha_id", "mes_lancamento"], as_index=False)["valor"]
            .sum()
            .rename(columns={"mes_lancamento": "mes", "valor": "real"})
        )
    else:
        real_grp = pd.DataFrame(columns=["linha_id", "mes", "real"])

    # Requisições pendentes de NF (nf_recebida == 0) por cod_agrupador e mês de competência
    if not df_req.empty:
        req_f = df_req[
            (pd.to_numeric(df_req["ano_competencia"], errors="coerce") == int(ano))
            & (pd.to_numeric(df_req["nf_recebida"], errors="coerce").fillna(0) == 0)
            & (df_req["tipo_servico"].astype(str).str.upper() != "CANCELADO")
        ].copy()
        req_f["valor"] = pd.to_numeric(req_f["valor"], errors="coerce").fillna(0.0)
        req_grp = (
            req_f.groupby(["cod_agrupador", "mes_competencia"], as_index=False)["valor"]
            .sum()
            .rename(columns={"mes_competencia": "mes", "valor": "req_pendente"})
        )
    else:
        req_grp = pd.DataFrame(columns=["cod_agrupador", "mes", "req_pendente"])

    merged = plan_f.merge(df_linhas, on="linha_id", how="left")
    merged = merged.merge(real_grp, on=["linha_id", "mes"], how="left")
    merged["real"] = merged["real"].fillna(0.0)

    merged = merged.merge(req_grp, on=["cod_agrupador", "mes"], how="left")
    merged["req_pendente"] = merged["req_pendente"].fillna(0.0)

    # Forecast efetivo considera o forecast editado manualmente + requisições pendentes vinculadas ao agrupador/mês
    # (se você já embutiu no forecast manual, pode usar forecast_manual ou forecast_com_req)
    merged["forecast_efetivo"] = merged["forecast"] + merged["req_pendente"]
    merged["variacao_real_vs_fct"] = merged["real"] - merged["forecast"]
    return merged
