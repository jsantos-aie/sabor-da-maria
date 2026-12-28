"""Apoio aos testes: a planilha real e uma fábrica de planilhas pequenas."""

import sys
from pathlib import Path

import pytest
from openpyxl import Workbook

# Os testes não deixam __pycache__ em sabor/: a pasta é copiada como está ao instalar o perfil.
sys.dont_write_bytecode = True

PLANILHA_REAL = Path(__file__).resolve().parents[2] / "dados" / "despensa_dona_maria.xlsx"


def tem_numero(valor) -> bool:
    """Retorna True se houver qualquer int/float cru (exceto bool) dentro de uma resposta MCP."""
    if isinstance(valor, bool):
        return False
    if isinstance(valor, (int, float)):
        return True
    if isinstance(valor, dict):
        return any(tem_numero(v) for v in valor.values())
    if isinstance(valor, list):
        return any(tem_numero(v) for v in valor)
    return False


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
