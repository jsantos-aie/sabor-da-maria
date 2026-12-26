"""Lê a planilha da despensa e calcula o custo de uma quantidade de ingrediente.

Regras do PRD que moram aqui:
  R1: custo unitário = preço total pago ÷ quantidade comprada, em g, ml ou unidade.
  R2: item sem peso conhecido não tem custo por grama. O sistema informa; quem pergunta é o agente.

Nada aqui devolve zero para dizer "não sei". Cada situação tem nome próprio.
"""

import re
import unicodedata
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from pathlib import Path

from openpyxl import load_workbook

from sabor.dinheiro import centavos
from sabor.unidades import GRAMA, MILILITRO, UNIDADE, ErroUnidade, interpretar_unidade, para_decimal

ABA_ESTOQUE = "Despensa"
ABA_PRECOS = "Precos"

_GRANDEZA = {GRAMA: "peso", MILILITRO: "volume", UNIDADE: "unidade"}
_PALAVRAS_VAZIAS = {"de", "da", "do", "das", "dos", "em", "a", "o", "e"}


class ErroPlanilha(ValueError):
    """A planilha tem um defeito que impede a leitura. A mensagem diz qual item ou aba."""


class Situacao(StrEnum):
    CALCULADO = "calculado"
    NAO_ENCONTRADO = "nao_encontrado"
    AMBIGUO = "ambiguo"
    SEM_CUSTO_NESSA_UNIDADE = "sem_custo_nessa_unidade"


@dataclass(frozen=True)
class Item:
    """Um ingrediente da despensa. Quantidades na unidade-base (g, ml ou un)."""

    nome: str
    base: str
    estoque: Decimal
    comprado: Decimal
    preco_total: Decimal
    unidade_original: str

    @property
    def custo_unitario(self) -> Decimal:
        """R1: preço total pago ÷ quantidade comprada. Valor exato, sem arredondar."""
        return self.preco_total / self.comprado


@dataclass(frozen=True)
class Custo:
    """Resposta a "quanto custa esta quantidade?". `valor` só existe quando foi calculado."""

    situacao: Situacao
    pedido: str
    quantidade: Decimal
    unidade: str
    ingrediente: str | None = None
    item: Item | None = None
    quantidade_na_base: Decimal | None = None
    valor_exato: Decimal | None = None
    valor: Decimal | None = None
    motivo: str | None = None
    falta_saber: str | None = None
    candidatos: tuple[str, ...] = ()
    # Peso de uma unidade, em gramas, quando ela informou na conversa e a conta precisou dele.
    peso_da_unidade: Decimal | None = None


def _palavras(texto: str) -> tuple[str, ...]:
    sem_acento = "".join(
        letra for letra in unicodedata.normalize("NFKD", str(texto)) if not unicodedata.combining(letra)
    )
    todas = re.findall(r"[a-z0-9]+", sem_acento.lower())
    return tuple(palavra for palavra in todas if palavra not in _PALAVRAS_VAZIAS)


def _mesma_palavra(a: str, b: str) -> bool:
    """Igual, ou singular e plural da mesma palavra ("ovo" e "ovos", "tomate" e "tomates")."""
    if a == b:
        return True
    curta, longa = sorted((a, b), key=len)
    return len(curta) >= 3 and longa in (curta + "s", curta + "es")


class Despensa:
    def __init__(self, itens: tuple[Item, ...]):
        self.itens = itens

    def item(self, nome: str) -> Item:
        """O item com exatamente este nome. Para busca por nome parecido, use `procurar`."""
        for item in self.itens:
            if item.nome == nome:
                return item
        raise KeyError(nome)

    def procurar(self, nome: str) -> tuple[Item, ...]:
        """Itens que batem com o nome pedido. Pode voltar nenhum, um ou vários; nunca escolhe."""
        pedido = _palavras(nome)
        if not pedido:
            return ()
        exatos = tuple(item for item in self.itens if _palavras(item.nome) == pedido)
        if exatos:
            return exatos
        return tuple(
            item
            for item in self.itens
            if all(any(_mesma_palavra(p, q) for q in _palavras(item.nome)) for p in pedido)
        )

    def custo(
        self,
        ingrediente: str,
        quantidade: Decimal,
        unidade: str,
        peso_da_unidade: Decimal | None = None,
    ) -> Custo:
        """R1 aplicada a uma quantidade. Levanta ErroUnidade se a unidade do pedido não existe.

        `peso_da_unidade` é o peso de uma unidade em gramas, dito por ela na conversa. Liga
        gramas e unidades: "50 g da cobertura, que pesa 1 kg" ou "2 cebolas de 150 g".
        """
        if not isinstance(quantidade, Decimal):
            raise TypeError(f"quantidade precisa ser Decimal, e veio {type(quantidade).__name__}")
        if quantidade <= 0:
            raise ValueError(f"a quantidade precisa ser maior que zero, e veio {quantidade}")
        if peso_da_unidade is not None:
            if not isinstance(peso_da_unidade, Decimal):
                raise TypeError(f"o peso precisa ser Decimal, e veio {type(peso_da_unidade).__name__}")
            if peso_da_unidade <= 0:
                raise ValueError(f"o peso da unidade precisa ser maior que zero, e veio {peso_da_unidade}")
        medida = interpretar_unidade(unidade, "no pedido")
        pedido = dict(pedido=ingrediente, quantidade=quantidade, unidade=unidade)

        achados = self.procurar(ingrediente)
        if not achados:
            return Custo(
                Situacao.NAO_ENCONTRADO,
                motivo=f"Não há {ingrediente!r} na despensa. Isso não quer dizer que custa zero.",
                **pedido,
            )
        if len(achados) > 1:
            nomes = tuple(item.nome for item in achados)
            return Custo(
                Situacao.AMBIGUO,
                motivo=f"{ingrediente!r} pode ser mais de um item da despensa.",
                falta_saber=f"qual destes ela quer dizer: {', '.join(nomes)}",
                candidatos=nomes,
                **pedido,
            )

        item = achados[0]
        achado = dict(ingrediente=item.nome, item=item, **pedido)
        na_base = quantidade * medida.fator
        if medida.base == item.base:
            exato = na_base * item.custo_unitario
            peso_usado = None
        elif peso_da_unidade is not None and {medida.base, item.base} == {GRAMA, UNIDADE}:
            peso_usado = peso_da_unidade
            if item.base == UNIDADE:
                # Pedido em gramas, item comprado por unidade: preço ÷ (unidades × peso) por grama.
                exato = na_base * item.preco_total / (item.comprado * peso_usado)
            else:
                # Pedido em unidades, item comprado por peso: as unidades viram gramas.
                na_base = na_base * peso_usado
                exato = na_base * item.custo_unitario
        else:
            return Custo(Situacao.SEM_CUSTO_NESSA_UNIDADE, **_sem_conversao(item, medida.base), **achado)

        return Custo(
            Situacao.CALCULADO,
            quantidade_na_base=na_base,
            valor_exato=exato,
            valor=centavos(exato),
            peso_da_unidade=peso_usado,
            **achado,
        )


def _sem_conversao(item: Item, base_pedida: str) -> dict[str, str]:
    """Explica por que não há custo na unidade pedida e o que falta saber (R2)."""
    comprado = f"{item.nome} foi comprado por {_GRANDEZA[item.base]} ({item.unidade_original!r})"
    if item.base == UNIDADE:
        alvo = "peso" if base_pedida == GRAMA else "volume"
        return dict(
            motivo=f"{comprado}, e a planilha não diz o {alvo} de cada unidade. "
            f"Sem o {alvo}, não há custo por {base_pedida}.",
            falta_saber=f"o {alvo} de uma unidade de {item.nome}",
        )
    if base_pedida == UNIDADE:
        medida = "pesa" if item.base == GRAMA else "tem de volume"
        return dict(
            motivo=f"{comprado}, e a planilha não diz quanto {medida} uma unidade. "
            "Sem isso, não há custo por unidade.",
            falta_saber=f"quanto {medida} uma unidade de {item.nome}",
        )
    return dict(
        motivo=f"{comprado}, e peso e volume não se convertem sem saber a densidade.",
        falta_saber=f"a quantidade de {item.nome} em {item.base}",
    )


# --- Leitura da planilha ---------------------------------------------------------------------


def _linhas(pasta, aba: str, colunas: int) -> dict[str, tuple]:
    if aba not in pasta.sheetnames:
        raise ErroPlanilha(f"A planilha não tem a aba {aba!r}. Abas encontradas: {pasta.sheetnames}.")
    linhas: dict[str, tuple] = {}
    for linha in pasta[aba].iter_rows(min_row=2, max_col=colunas, values_only=True):
        if all(celula is None for celula in linha):
            continue
        nome = str(linha[0] or "").strip()
        if not nome:
            raise ErroPlanilha(f"Há uma linha sem nome de ingrediente na aba {aba!r}: {linha}.")
        if nome in linhas:
            raise ErroPlanilha(f"{nome!r} aparece mais de uma vez na aba {aba!r}.")
        linhas[nome] = linha[1:]
    return linhas


def _numero(valor: object, nome: str, coluna: str, *, aceita_zero: bool) -> Decimal:
    try:
        numero = para_decimal(valor)
    except ValueError:
        raise ErroPlanilha(f"{nome!r} está com {coluna} inválido: {valor!r}.") from None
    if numero < 0 or (numero == 0 and not aceita_zero):
        raise ErroPlanilha(f"{nome!r} está com {coluna} inválido: {valor!r}.")
    return numero


def carregar(caminho: str | Path) -> Despensa:
    """Lê as abas Despensa e Precos. A planilha nunca é alterada."""
    pasta = load_workbook(caminho, read_only=True, data_only=True)
    try:
        estoque = _linhas(pasta, ABA_ESTOQUE, 3)
        precos = _linhas(pasta, ABA_PRECOS, 4)
    finally:
        pasta.close()

    so_no_estoque = sorted(set(estoque) - set(precos))
    so_nos_precos = sorted(set(precos) - set(estoque))
    if so_no_estoque:
        raise ErroPlanilha(f"Está na aba {ABA_ESTOQUE!r} e falta na aba {ABA_PRECOS!r}: {', '.join(so_no_estoque)}.")
    if so_nos_precos:
        raise ErroPlanilha(f"Está na aba {ABA_PRECOS!r} e falta na aba {ABA_ESTOQUE!r}: {', '.join(so_nos_precos)}.")

    itens = []
    for nome, (qtd_estoque, un_estoque) in estoque.items():
        qtd_comprada, un_comprada, preco = precos[nome]
        medida_estoque = interpretar_unidade(un_estoque or "", f"{nome!r}, aba {ABA_ESTOQUE!r}")
        medida_compra = interpretar_unidade(un_comprada or "", f"{nome!r}, aba {ABA_PRECOS!r}")
        if medida_estoque.base != medida_compra.base:
            raise ErroPlanilha(
                f"{nome!r} está em {un_estoque!r} na aba {ABA_ESTOQUE!r} e em {un_comprada!r} "
                f"na aba {ABA_PRECOS!r}. As duas precisam ser peso, volume ou unidade."
            )
        itens.append(
            Item(
                nome=nome,
                base=medida_compra.base,
                estoque=_numero(qtd_estoque, nome, "estoque", aceita_zero=True) * medida_estoque.fator,
                comprado=_numero(qtd_comprada, nome, "quantidade comprada", aceita_zero=False) * medida_compra.fator,
                preco_total=_numero(preco, nome, "preço", aceita_zero=True),
                unidade_original=str(un_comprada).strip(),
            )
        )
    return Despensa(tuple(itens))
