"""Apoio aos testes: a planilha real e uma fábrica de planilhas pequenas."""

from pathlib import Path

import pytest
from openpyxl import Workbook

PLANILHA_REAL = Path(__file__).resolve().parents[2] / "dados" / "despensa_dona_maria.xlsx"


@pytest.fixture(scope="session")
def despensa():
    from sabor.despensa import carregar

    return carregar(PLANILHA_REAL)


@pytest.fixture
def criar_planilha(tmp_path):
    """Monta uma planilha com as duas abas a partir de listas de linhas."""

    def _criar(estoque, precos):
        pasta = Workbook()
        aba = pasta.active
        aba.title = "Despensa"
        aba.append(["Ingrediente", "Quantidade em estoque", "Unidade"])
        for linha in estoque:
            aba.append(list(linha))
        aba = pasta.create_sheet("Precos")
        aba.append(["Ingrediente", "Quantidade comprada", "Unidade", "Preço total pago (R$)"])
        for linha in precos:
            aba.append(list(linha))
        caminho = tmp_path / "despensa.xlsx"
        pasta.save(caminho)
        return caminho

    return _criar
