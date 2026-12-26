"""Regras da Etapa 3: registrar respostas, persistir pesos de unidade e avaliar receitas.

Regras do PRD que moram aqui:
  R2: item sem peso conhecido não tem custo por grama (o peso dito por ela agora fica no SQLite).
  R3: um prato só é viável com todas as exigências da receita respondidas.
  R4: "ninguém perguntou" é diferente de "não tem"; os dois impedem o aceite.

Nenhum valor sai como número cru (int/float): todo texto sai pronto para o modelo repetir.
"""

from decimal import Decimal
from pathlib import Path
from typing import Any

from sabor.despensa import ErroPlanilha, Situacao, carregar
from sabor.dinheiro import numero
from sabor.estado import Estado, PesoUnidade, StatusResposta, normalizar_chave
from sabor.unidades import GRAMA, UNIDADE, ErroUnidade, interpretar_unidade, para_decimal


def _erro_no_pedido(motivo: str) -> dict[str, Any]:
    return {"situacao": "erro_no_pedido", "motivo": motivo}


def _quantidade(valor: Decimal, base: str) -> str:
    return f"{numero(valor)} {base}"


def _inteiro_positivo(valor: object, nome_campo: str) -> Decimal:
    dec = para_decimal(valor)
    if dec <= 0 or dec != dec.to_integral_value():
        raise ValueError(f"{nome_campo} precisa ser um número inteiro maior que zero, e veio {valor!r}.")
    return dec


def registrar_resposta_cozinha(
    banco: str | Path,
    categoria: str,
    item: str,
    status: str,
    frase_original: str,
) -> dict[str, Any]:
    """Grava no SQLite o que a Dona Maria disse sobre equipamento, técnica ou operação."""
    try:
        resposta = Estado(banco).registrar_resposta(categoria, item, status, frase_original)
    except ValueError as erro:
        return _erro_no_pedido(str(erro))

    return {
        "situacao": "registrado",
        "item": resposta.rotulo,
        "categoria": resposta.categoria.value,
        "status": resposta.status.value,
        "frase_original": resposta.frase_original,
    }


def registrar_peso_de_unidade(
    planilha: str | Path,
    banco: str | Path,
    ingrediente: str,
    peso: object,
    unidade: str,
    frase_original: str,
) -> dict[str, Any]:
    """Converte peso + unidade em gramas e salva no SQLite para um item da despensa."""
    ingrediente = (ingrediente or "").strip()
    unidade = (unidade or "").strip()
    frase = (frase_original or "").strip()
    if not ingrediente:
        return _erro_no_pedido("Informe o nome do ingrediente.")
    if not unidade:
        return _erro_no_pedido("Informe a unidade do peso: g ou kg.")
    if not frase:
        return _erro_no_pedido("Informe a frase original em que ela disse o peso.")

    try:
        peso_dec = para_decimal(peso)
    except ValueError:
        return _erro_no_pedido(f"O peso precisa ser um número, e veio {peso!r}.")
    if peso_dec <= 0:
        return _erro_no_pedido("O peso da unidade precisa ser maior que zero.")

    try:
        medida = interpretar_unidade(unidade, "no peso da unidade")
    except ErroUnidade as erro:
        return _erro_no_pedido(str(erro))
    if medida.base != GRAMA:
        return _erro_no_pedido(
            f"O peso da unidade precisa estar em peso (g ou kg), e veio {unidade!r}."
        )

    try:
        despensa = carregar(planilha)
    except (ErroPlanilha, ErroUnidade) as erro:
        return {"situacao": "erro_na_planilha", "motivo": str(erro)}
    except OSError as erro:
        return {"situacao": "erro_na_planilha", "motivo": f"Não consegui abrir a planilha: {erro}"}

    achados = despensa.procurar(ingrediente)
    if not achados:
        return {
            "situacao": Situacao.NAO_ENCONTRADO.value,
            "motivo": f"Não há {ingrediente!r} na despensa.",
        }
    if len(achados) > 1:
        nomes = [item.nome for item in achados]
        return {
            "situacao": Situacao.AMBIGUO.value,
            "motivo": f"{ingrediente!r} pode ser mais de um item da despensa.",
            "candidatos": nomes,
            "falta_perguntar": f"qual destes ela quer dizer: {', '.join(nomes)}",
        }

    item = achados[0]
    peso_g = peso_dec * medida.fator
    salvo = Estado(banco).registrar_peso_unidade(item.nome, peso_g, frase)
    return {
        "situacao": "registrado",
        "ingrediente": salvo.ingrediente,
        "peso_da_unidade": _quantidade(salvo.peso_g, GRAMA),
        "frase_original": salvo.frase_original,
    }


def _origem_porcoes(porcoes_receita: Decimal, porcoes_delivery: Decimal | None) -> tuple[str, str]:
    if porcoes_delivery is None:
        texto = numero(porcoes_receita, casas=0)
        return texto, f"Rendimento informado pela receita ({texto} porções)."
    texto_del = numero(porcoes_delivery, casas=0)
    texto_rec = numero(porcoes_receita, casas=0)
    return (
        texto_del,
        f"Ajustado por ela para o delivery ({texto_del} porções; a receita original rende {texto_rec}).",
    )


def avaliar_receita(
    planilha: str | Path,
    banco: str | Path,
    nome_prato: str,
    porcoes_receita: object,
    ingredientes: list[dict[str, Any]],
    exigencias: list[str],
    porcoes_delivery: object = None,
    ressalvas_confirmadas: list[str] | None = None,
) -> dict[str, Any]:
    """Avalia se a Dona Maria consegue fazer um prato, o que falta comprar e o que falta perguntar."""
    prato = (nome_prato or "").strip()
    if not prato:
        return _erro_no_pedido("Informe o nome do prato.")

    try:
        rec_porcoes = _inteiro_positivo(porcoes_receita, "porcoes_receita")
    except ValueError as erro:
        return _erro_no_pedido(str(erro))

    if porcoes_delivery in (None, "", 0):
        del_porcoes = None
    else:
        try:
            del_porcoes = _inteiro_positivo(porcoes_delivery, "porcoes_delivery")
        except ValueError as erro:
            return _erro_no_pedido(str(erro))

    if not ingredientes:
        return _erro_no_pedido("Informe a lista de ingredientes da receita.")

    exigencias_limpas: list[tuple[str, str]] = []
    vistas: set[str] = set()
    for exig in exigencias or []:
        rotulo = " ".join(str(exig).split())
        if not rotulo:
            continue
        chave = normalizar_chave(rotulo)
        if chave not in vistas:
            vistas.add(chave)
            exigencias_limpas.append((chave, rotulo))

    if not exigencias_limpas:
        return _erro_no_pedido(
            "Informe a lista de exigências da receita (equipamentos, técnicas e condições de operação). "
            "Sem conferir as exigências, o prato não pode ser avaliado."
        )

    try:
        despensa = carregar(planilha)
    except (ErroPlanilha, ErroUnidade) as erro:
        return {"situacao": "erro_na_planilha", "motivo": str(erro)}
    except OSError as erro:
        return {"situacao": "erro_na_planilha", "motivo": f"Não consegui abrir a planilha: {erro}"}

    estado = Estado(banco)
    confirmadas_set = {
        normalizar_chave(str(item))
        for item in (ressalvas_confirmadas or [])
        if str(item).strip()
    }

    # --- 1. Conferência das exigências (R3, R4 e ressalvas) ---
    impedimentos: list[dict[str, str]] = []
    nao_perguntadas: list[str] = []
    ressalvas_pendentes: list[dict[str, str]] = []
    exigencias_atendidas: list[str] = []
    avisos: list[str] = []

    for chave, rotulo in exigencias_limpas:
        resposta = estado.buscar_resposta(rotulo)
        if resposta is None:
            nao_perguntadas.append(rotulo)
        elif resposta.status is StatusResposta.NAO:
            impedimentos.append(
                {
                    "item": resposta.rotulo,
                    "categoria": resposta.categoria.value,
                    "frase_original": resposta.frase_original,
                }
            )
        elif resposta.status is StatusResposta.COM_RESSALVA:
            if chave in confirmadas_set:
                exigencias_atendidas.append(f"{resposta.rotulo} (com ressalva confirmada para este prato)")
                avisos.append(
                    f"{resposta.rotulo} tem ressalva ({resposta.frase_original}), confirmada por ela para {prato}."
                )
            else:
                ressalvas_pendentes.append(
                    {
                        "item": resposta.rotulo,
                        "categoria": resposta.categoria.value,
                        "frase_original": resposta.frase_original,
                    }
                )
        else:
            exigencias_atendidas.append(resposta.rotulo)

    # --- 2. Conferência dos ingredientes e estoque ---
    tem_na_despensa: list[dict[str, str]] = []
    falta_comprar: list[dict[str, str]] = []
    pendencias_ingredientes: list[dict[str, Any]] = []

    # Acumula quantidades por item da despensa para somar repetidos antes de comparar estoque.
    agrupados: dict[str, dict[str, Any]] = {}
    pesos_usados: dict[str, PesoUnidade] = {}

    for entrada in ingredientes:
        nome_pedido = str(entrada.get("ingrediente") or "").strip()
        qtd_bruta = entrada.get("quantidade")
        un_bruta = str(entrada.get("unidade") or "").strip()
        if not nome_pedido or not un_bruta:
            return _erro_no_pedido("Cada ingrediente precisa ter nome, quantidade e unidade.")
        try:
            qtd_dec = para_decimal(qtd_bruta)
        except ValueError:
            return _erro_no_pedido(f"A quantidade de {nome_pedido!r} precisa ser um número, e veio {qtd_bruta!r}.")
        if qtd_dec <= 0:
            return _erro_no_pedido(f"A quantidade de {nome_pedido!r} precisa ser maior que zero.")
        try:
            medida = interpretar_unidade(un_bruta, f"em {nome_pedido!r}")
        except ErroUnidade as erro:
            return _erro_no_pedido(str(erro))

        achados = despensa.procurar(nome_pedido)
        if not achados:
            qtd_base = qtd_dec * medida.fator
            falta_comprar.append(
                {
                    "ingrediente": nome_pedido,
                    "quantidade": _quantidade(qtd_base, medida.base),
                    "motivo": "Não está na despensa.",
                }
            )
            continue

        if len(achados) > 1:
            nomes = [item.nome for item in achados]
            pendencias_ingredientes.append(
                {
                    "ingrediente": nome_pedido,
                    "situacao": Situacao.AMBIGUO.value,
                    "candidatos": nomes,
                    "falta_perguntar": f"qual destes ela quer dizer: {', '.join(nomes)}",
                }
            )
            continue

        item = achados[0]
        peso_salvo = estado.buscar_peso_unidade(item.nome)
        peso_decimal = peso_salvo.peso_g if peso_salvo is not None else None
        custo = despensa.custo(item.nome, qtd_dec, un_bruta, peso_decimal)
        if custo.situacao is not Situacao.CALCULADO:
            pendencia: dict[str, Any] = {
                "ingrediente": item.nome,
                "situacao": custo.situacao.value,
                "motivo": custo.motivo,
            }
            if custo.falta_saber:
                pendencia["falta_perguntar"] = custo.falta_saber
            pendencias_ingredientes.append(pendencia)
            continue

        assert custo.quantidade_na_base is not None
        if custo.peso_da_unidade is not None and peso_salvo is not None:
            base_comp = GRAMA
            estoque_comp = item.estoque * peso_salvo.peso_g if item.base == UNIDADE else item.estoque
            pesos_usados[item.nome] = peso_salvo
        else:
            base_comp = item.base
            estoque_comp = item.estoque

        grupo = agrupados.get(item.nome)
        if grupo is None:
            agrupados[item.nome] = {
                "item": item,
                "base": base_comp,
                "estoque": estoque_comp,
                "necessario": custo.quantidade_na_base,
            }
        elif grupo["base"] == base_comp:
            grupo["necessario"] += custo.quantidade_na_base
        else:
            # Mistura de 'un' e 'g' para o mesmo item: converte tudo para 'g' pelo peso salvo.
            assert peso_salvo is not None
            if grupo["base"] == UNIDADE and base_comp == GRAMA:
                grupo["base"] = GRAMA
                grupo["estoque"] = item.estoque * peso_salvo.peso_g
                grupo["necessario"] = grupo["necessario"] * peso_salvo.peso_g + custo.quantidade_na_base
            else:
                grupo["necessario"] += custo.quantidade_na_base * peso_salvo.peso_g
            pesos_usados[item.nome] = peso_salvo

    for nome_item, grupo in agrupados.items():
        base_comp = grupo["base"]
        estoque_comp: Decimal = grupo["estoque"]
        necessario: Decimal = grupo["necessario"]
        if estoque_comp >= necessario:
            info = {
                "ingrediente": nome_item,
                "precisa": _quantidade(necessario, base_comp),
                "em_estoque": _quantidade(estoque_comp, base_comp),
            }
            if nome_item in pesos_usados:
                peso_s = pesos_usados[nome_item]
                info["peso_informado"] = (
                    f"{_quantidade(peso_s.peso_g, GRAMA)} por unidade ({peso_s.frase_original})."
                )
            tem_na_despensa.append(info)
        elif estoque_comp > 0:
            info = {
                "ingrediente": nome_item,
                "precisa": _quantidade(necessario, base_comp),
                "em_estoque": _quantidade(estoque_comp, base_comp),
            }
            if nome_item in pesos_usados:
                peso_s = pesos_usados[nome_item]
                info["peso_informado"] = (
                    f"{_quantidade(peso_s.peso_g, GRAMA)} por unidade ({peso_s.frase_original})."
                )
            tem_na_despensa.append(info)
            falta_comprar.append(
                {
                    "ingrediente": nome_item,
                    "quantidade": _quantidade(necessario - estoque_comp, base_comp),
                    "motivo": "Tem na despensa, mas não o suficiente para a receita.",
                }
            )
        else:
            falta_comprar.append(
                {
                    "ingrediente": nome_item,
                    "quantidade": _quantidade(necessario, base_comp),
                    "motivo": "Estoque zerado na despensa.",
                }
            )

    for nome_item, peso_s in pesos_usados.items():
        avisos.append(
            f"Para {nome_item}, foi usado o peso de {_quantidade(peso_s.peso_g, GRAMA)} por unidade "
            f"informado por ela ({peso_s.frase_original}). Esse peso não está na planilha."
        )

    porcoes_txt, origem_porcoes = _origem_porcoes(rec_porcoes, del_porcoes)
    comum: dict[str, Any] = {
        "prato": prato,
        "porcoes": porcoes_txt,
        "origem_porcoes": origem_porcoes,
        "tem_na_despensa": tem_na_despensa,
        "falta_comprar": falta_comprar,
    }

    # --- 3. Precedência da decisão ---
    if impedimentos:
        descricoes = [f"{imp['item']} (ela disse: {imp['frase_original']})" for imp in impedimentos]
        return {
            "situacao": "inviavel",
            "motivo": f"{prato} não pode ser feito porque falta: {'; '.join(descricoes)}.",
            "impedimentos": impedimentos,
            **comum,
        }

    if nao_perguntadas or pendencias_ingredientes:
        perguntas = [f"se ela tem ou consegue fazer: {rotulo}" for rotulo in nao_perguntadas]
        for pend in pendencias_ingredientes:
            if "falta_perguntar" in pend:
                perguntas.append(pend["falta_perguntar"])
        resposta_pendente: dict[str, Any] = {
            "situacao": "falta_informacao",
            "falta_perguntar": perguntas,
            "exigencias_nao_perguntadas": nao_perguntadas,
            **comum,
        }
        if pendencias_ingredientes:
            resposta_pendente["pendencias_ingredientes"] = pendencias_ingredientes
        return resposta_pendente

    if ressalvas_pendentes:
        perguntas_ressalva = [
            f"se, mesmo com a ressalva em {r['item']} (\"{r['frase_original']}\"), "
            f"ela confirma que dá para fazer {prato}"
            for r in ressalvas_pendentes
        ]
        return {
            "situacao": "precisa_confirmar_ressalva",
            "ressalvas": ressalvas_pendentes,
            "falta_perguntar": perguntas_ressalva,
            **comum,
        }

    resultado: dict[str, Any] = {
        "situacao": "viavel",
        "exigencias_atendidas": exigencias_atendidas,
        **comum,
    }
    if avisos:
        resultado["avisos"] = avisos
    return resultado
