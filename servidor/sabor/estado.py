"""Estado persistente no SQLite (ADR-0005): respostas da Dona Maria e pesos de itens por unidade.

"Ninguém perguntou" (linha ausente) é diferente de "não tem" (status = 'nao').
Valores decimais são gravados como TEXT, nunca REAL/float (ADR-0007).
"""

import sqlite3
import unicodedata
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from enum import StrEnum
from pathlib import Path

from sabor.unidades import para_decimal


class Categoria(StrEnum):
    EQUIPAMENTO = "equipamento"
    TECNICA = "tecnica"
    OPERACAO = "operacao"


class StatusResposta(StrEnum):
    SIM = "sim"
    NAO = "nao"
    COM_RESSALVA = "com_ressalva"


@dataclass(frozen=True)
class Resposta:
    chave: str
    rotulo: str
    categoria: Categoria
    status: StatusResposta
    frase_original: str
    atualizado_em: str


@dataclass(frozen=True)
class PesoUnidade:
    ingrediente: str
    peso_g: Decimal
    frase_original: str
    atualizado_em: str


_DDL = """
CREATE TABLE IF NOT EXISTS respostas (
    chave TEXT PRIMARY KEY,
    rotulo TEXT NOT NULL,
    categoria TEXT NOT NULL CHECK (categoria IN ('equipamento', 'tecnica', 'operacao')),
    status TEXT NOT NULL CHECK (status IN ('sim', 'nao', 'com_ressalva')),
    frase_original TEXT NOT NULL,
    atualizado_em TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS pesos_unidade (
    ingrediente TEXT PRIMARY KEY,
    peso_g TEXT NOT NULL,
    frase_original TEXT NOT NULL,
    atualizado_em TEXT NOT NULL
);
"""


def normalizar_chave(texto: str) -> str:
    """Normaliza um rótulo para comparação: minúsculo, sem acento e sem espaço sobrando."""
    limpo = " ".join(str(texto).split()).lower()
    if not limpo:
        raise ValueError("O item não pode ficar vazio.")
    sem_acento = "".join(
        letra for letra in unicodedata.normalize("NFKD", limpo) if not unicodedata.combining(letra)
    )
    return sem_acento


def _agora_utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Estado:
    """Acesso ao banco SQLite do perfil. Cria as tabelas se ainda não existirem."""

    def __init__(self, caminho: str | Path):
        self.caminho = Path(caminho)
        self.caminho.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._conectar()) as con:
            with con:
                con.executescript(_DDL)

    def _conectar(self) -> sqlite3.Connection:
        con = sqlite3.connect(self.caminho)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA journal_mode=WAL")
        con.execute("PRAGMA foreign_keys=ON")
        return con

    def registrar_resposta(
        self,
        categoria: str | Categoria,
        item: str,
        status: str | StatusResposta,
        frase_original: str,
    ) -> Resposta:
        try:
            cat = categoria if isinstance(categoria, Categoria) else Categoria(str(categoria).strip().lower())
        except ValueError:
            aceitas = ", ".join(c.value for c in Categoria)
            raise ValueError(f"Categoria inválida: {categoria!r}. Use uma de: {aceitas}.") from None

        try:
            st = status if isinstance(status, StatusResposta) else StatusResposta(str(status).strip().lower())
        except ValueError:
            aceitos = ", ".join(s.value for s in StatusResposta)
            raise ValueError(f"Status inválido: {status!r}. Use um de: {aceitos}.") from None

        rotulo = " ".join(str(item).split())
        chave = normalizar_chave(rotulo)
        frase = str(frase_original).strip()
        if not frase:
            raise ValueError("A frase original dita pela Dona Maria é obrigatória.")

        agora = _agora_utc()
        with closing(self._conectar()) as con:
            with con:
                con.execute(
                    """
                    INSERT INTO respostas (chave, rotulo, categoria, status, frase_original, atualizado_em)
                    VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT(chave) DO UPDATE SET
                        rotulo = excluded.rotulo,
                        categoria = excluded.categoria,
                        status = excluded.status,
                        frase_original = excluded.frase_original,
                        atualizado_em = excluded.atualizado_em
                    """,
                    (chave, rotulo, cat.value, st.value, frase, agora),
                )
        return Resposta(chave, rotulo, cat, st, frase, agora)

    def buscar_resposta(self, item: str) -> Resposta | None:
        if not str(item).strip():
            return None
        chave = normalizar_chave(item)
        with closing(self._conectar()) as con:
            linha = con.execute(
                "SELECT chave, rotulo, categoria, status, frase_original, atualizado_em "
                "FROM respostas WHERE chave = ?",
                (chave,),
            ).fetchone()
        if linha is None:
            return None
        return Resposta(
            chave=linha["chave"],
            rotulo=linha["rotulo"],
            categoria=Categoria(linha["categoria"]),
            status=StatusResposta(linha["status"]),
            frase_original=linha["frase_original"],
            atualizado_em=linha["atualizado_em"],
        )

    def listar_respostas(self) -> tuple[Resposta, ...]:
        with closing(self._conectar()) as con:
            linhas = con.execute(
                "SELECT chave, rotulo, categoria, status, frase_original, atualizado_em "
                "FROM respostas ORDER BY categoria, chave"
            ).fetchall()
        return tuple(
            Resposta(
                chave=linha["chave"],
                rotulo=linha["rotulo"],
                categoria=Categoria(linha["categoria"]),
                status=StatusResposta(linha["status"]),
                frase_original=linha["frase_original"],
                atualizado_em=linha["atualizado_em"],
            )
            for linha in linhas
        )

    def registrar_peso_unidade(
        self,
        ingrediente: str,
        peso_g: Decimal,
        frase_original: str,
    ) -> PesoUnidade:
        if not isinstance(peso_g, Decimal):
            raise TypeError(f"peso_g precisa ser Decimal, e veio {type(peso_g).__name__}")
        if peso_g <= 0:
            raise ValueError(f"O peso da unidade precisa ser maior que zero, e veio {peso_g}")
        nome = " ".join(str(ingrediente).split())
        if not nome:
            raise ValueError("O nome do ingrediente não pode ficar vazio.")
        frase = str(frase_original).strip()
        if not frase:
            raise ValueError("A frase original dita pela Dona Maria é obrigatória.")

        agora = _agora_utc()
        with closing(self._conectar()) as con:
            with con:
                con.execute(
                    """
                    INSERT INTO pesos_unidade (ingrediente, peso_g, frase_original, atualizado_em)
                    VALUES (?, ?, ?, ?)
                    ON CONFLICT(ingrediente) DO UPDATE SET
                        peso_g = excluded.peso_g,
                        frase_original = excluded.frase_original,
                        atualizado_em = excluded.atualizado_em
                    """,
                    (nome, str(peso_g), frase, agora),
                )
        return PesoUnidade(nome, peso_g, frase, agora)

    def buscar_peso_unidade(self, ingrediente: str) -> PesoUnidade | None:
        nome = " ".join(str(ingrediente).split())
        if not nome:
            return None
        with closing(self._conectar()) as con:
            linha = con.execute(
                "SELECT ingrediente, peso_g, frase_original, atualizado_em "
                "FROM pesos_unidade WHERE ingrediente = ?",
                (nome,),
            ).fetchone()
        if linha is None:
            return None
        return PesoUnidade(
            ingrediente=linha["ingrediente"],
            peso_g=para_decimal(linha["peso_g"]),
            frase_original=linha["frase_original"],
            atualizado_em=linha["atualizado_em"],
        )

    def listar_pesos_unidade(self) -> dict[str, PesoUnidade]:
        with closing(self._conectar()) as con:
            linhas = con.execute(
                "SELECT ingrediente, peso_g, frase_original, atualizado_em "
                "FROM pesos_unidade ORDER BY ingrediente"
            ).fetchall()
        return {
            linha["ingrediente"]: PesoUnidade(
                ingrediente=linha["ingrediente"],
                peso_g=para_decimal(linha["peso_g"]),
                frase_original=linha["frase_original"],
                atualizado_em=linha["atualizado_em"],
            )
            for linha in linhas
        }
