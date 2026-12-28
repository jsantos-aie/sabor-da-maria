"""Estado persistente no SQLite (ADR-0004): respostas, pesos, estoque extra, reservas, compras e pratos.

"Ninguém perguntou" (linha ausente) é diferente de "não tem" (status = 'nao').
Valores decimais são gravados como TEXT, nunca REAL/float (ADR-0005).
"""

import os
import sqlite3
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from enum import StrEnum
from pathlib import Path
from typing import Iterator

from sabor.formatacao import remover_acentos
from sabor.unidades import para_decimal

ORCAMENTO_INICIAL = Decimal("80.00")


def orcamento_inicial() -> Decimal:
    """Lê o orçamento inicial de SABOR_ORCAMENTO, ou usa o padrão de R$ 80,00."""
    bruto = os.environ.get("SABOR_ORCAMENTO", "").strip()
    if not bruto:
        return ORCAMENTO_INICIAL
    try:
        valor = para_decimal(bruto)
    except ValueError:
        raise ValueError(f"SABOR_ORCAMENTO inválido: {bruto!r}.") from None
    if valor < 0:
        raise ValueError(f"SABOR_ORCAMENTO não pode ser negativo: {bruto!r}.")
    return valor


class Categoria(StrEnum):
    EQUIPAMENTO = "equipamento"
    TECNICA = "tecnica"
    OPERACAO = "operacao"
    PREFERENCIA = "preferencia"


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


@dataclass(frozen=True)
class LoteExtra:
    quantidade: Decimal
    custo_unitario: Decimal
    origem: str


@dataclass(frozen=True)
class EstoqueExtra:
    ingrediente: str
    base: str
    quantidade: Decimal
    custo_unitario: Decimal
    origem: str
    atualizado_em: str
    lotes: tuple[LoteExtra, ...] = ()

    def abater_fifo(self, quantidade: Decimal) -> tuple[tuple[tuple[Decimal, Decimal], ...], "EstoqueExtra"]:
        """Consome em ordem FIFO pura e devolve `(fatias, novo_estoque_extra)` sem mutar `self`."""
        if quantidade <= 0:
            return (), self
        lotes_originais = self.lotes or (LoteExtra(self.quantidade, self.custo_unitario, self.origem),)
        restante = quantidade
        fatias: list[tuple[Decimal, Decimal]] = []
        lotes_restantes: list[LoteExtra] = []
        for lote in lotes_originais:
            if restante <= 0:
                lotes_restantes.append(lote)
                continue
            usar = min(lote.quantidade, restante)
            if usar > 0:
                fatias.append((usar, lote.custo_unitario))
                restante -= usar
            sobra_lote = lote.quantidade - usar
            if sobra_lote > 0:
                lotes_restantes.append(LoteExtra(sobra_lote, lote.custo_unitario, lote.origem))
        if restante > 0:
            fatias.append((restante, self.custo_unitario))
        nova_qtd = sum((l.quantidade for l in lotes_restantes), Decimal("0"))
        if nova_qtd > 0:
            novo_custo = sum((l.quantidade * l.custo_unitario for l in lotes_restantes), Decimal("0")) / nova_qtd
        else:
            novo_custo = self.custo_unitario
        novo_extra = EstoqueExtra(
            ingrediente=self.ingrediente,
            base=self.base,
            quantidade=nova_qtd,
            custo_unitario=novo_custo,
            origem=self.origem,
            atualizado_em=self.atualizado_em,
            lotes=tuple(lotes_restantes),
        )
        return tuple(fatias), novo_extra

    def consumir_fifo(self, quantidade: Decimal) -> tuple[tuple[Decimal, Decimal], ...]:
        """Devolve fatias (quantidade, custo_unitario) consumidas em ordem FIFO pura."""
        return self.abater_fifo(quantidade)[0]


@dataclass(frozen=True)
class PratoAceito:
    id: int
    chave: str
    nome: str
    status: str
    porcoes_receita: Decimal
    porcoes_delivery: Decimal | None
    porcoes_efetivas: Decimal
    custo_total_exato: Decimal
    custo_compras: Decimal
    preco_definido: Decimal | None
    aceito_em: str
    atualizado_em: str
    url_receita: str | None = None


@dataclass(frozen=True)
class ReservaEstoque:
    id: int
    prato_id: int
    origem: str
    ingrediente: str
    base: str
    quantidade: Decimal


@dataclass(frozen=True)
class CompraPrato:
    id: int
    prato_id: int
    ingrediente: str
    base: str
    quantidade_pacote: Decimal
    quantidade_usada: Decimal
    sobra: Decimal
    preco_pacote: Decimal
    custo_unitario: Decimal
    efetivada: bool
    estimativa: bool = False


@dataclass(frozen=True)
class ItemPrato:
    id: int
    prato_id: int
    ingrediente: str
    origem: str
    quantidade: Decimal
    base: str
    custo_unitario: Decimal
    subtotal_exato: Decimal


_DDL = """
CREATE TABLE IF NOT EXISTS respostas (
    chave TEXT NOT NULL,
    rotulo TEXT NOT NULL,
    categoria TEXT NOT NULL CHECK (categoria IN ('equipamento', 'tecnica', 'operacao', 'preferencia')),
    status TEXT NOT NULL CHECK (status IN ('sim', 'nao', 'com_ressalva')),
    frase_original TEXT NOT NULL,
    atualizado_em TEXT NOT NULL,
    PRIMARY KEY (categoria, chave)
);
CREATE TABLE IF NOT EXISTS pesos_unidade (
    ingrediente TEXT PRIMARY KEY,
    peso_g TEXT NOT NULL,
    frase_original TEXT NOT NULL,
    atualizado_em TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS estoque_extra (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    compra_id INTEGER REFERENCES compras_prato(id) ON DELETE SET NULL,
    ingrediente TEXT NOT NULL,
    base TEXT NOT NULL CHECK (base IN ('g', 'ml', 'un')),
    quantidade TEXT NOT NULL,
    custo_unitario TEXT NOT NULL,
    origem TEXT NOT NULL,
    atualizado_em TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS pratos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    chave TEXT NOT NULL,
    nome TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('aceito', 'desfeito')),
    porcoes_receita TEXT NOT NULL,
    porcoes_delivery TEXT,
    porcoes_efetivas TEXT NOT NULL,
    custo_total_exato TEXT NOT NULL,
    custo_compras TEXT NOT NULL,
    preco_definido TEXT,
    url_receita TEXT,
    aceito_em TEXT NOT NULL,
    atualizado_em TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_pratos_aceitos_chave
    ON pratos(chave) WHERE status = 'aceito';
CREATE TABLE IF NOT EXISTS reservas_estoque (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    prato_id INTEGER NOT NULL REFERENCES pratos(id) ON DELETE CASCADE,
    origem TEXT NOT NULL CHECK (origem IN ('despensa', 'extra')),
    ingrediente TEXT NOT NULL,
    base TEXT NOT NULL CHECK (base IN ('g', 'ml', 'un')),
    quantidade TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS compras_prato (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    prato_id INTEGER NOT NULL REFERENCES pratos(id) ON DELETE CASCADE,
    ingrediente TEXT NOT NULL,
    base TEXT NOT NULL CHECK (base IN ('g', 'ml', 'un')),
    quantidade_pacote TEXT NOT NULL,
    quantidade_usada TEXT NOT NULL,
    sobra TEXT NOT NULL,
    preco_pacote TEXT NOT NULL,
    custo_unitario TEXT NOT NULL,
    efetivada INTEGER NOT NULL DEFAULT 0 CHECK (efetivada IN (0, 1)),
    estimativa INTEGER NOT NULL DEFAULT 0 CHECK (estimativa IN (0, 1))
);
CREATE TABLE IF NOT EXISTS itens_prato (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    prato_id INTEGER NOT NULL REFERENCES pratos(id) ON DELETE CASCADE,
    ingrediente TEXT NOT NULL,
    origem TEXT NOT NULL CHECK (origem IN ('despensa', 'extra', 'compra')),
    quantidade TEXT NOT NULL,
    base TEXT NOT NULL CHECK (base IN ('g', 'ml', 'un')),
    custo_unitario TEXT NOT NULL,
    subtotal_exato TEXT NOT NULL
);
"""


def normalizar_chave(texto: str) -> str:
    """Normaliza um rótulo para comparação: minúsculo, sem acento e sem espaço sobrando."""
    limpo = " ".join(str(texto).split()).lower()
    if not limpo:
        raise ValueError("O item não pode ficar vazio.")
    return remover_acentos(limpo)


def _agora_utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _row_para_prato(linha: sqlite3.Row) -> PratoAceito:
    return PratoAceito(
        id=linha["id"],
        chave=linha["chave"],
        nome=linha["nome"],
        status=linha["status"],
        porcoes_receita=para_decimal(linha["porcoes_receita"]),
        porcoes_delivery=None if linha["porcoes_delivery"] is None else para_decimal(linha["porcoes_delivery"]),
        porcoes_efetivas=para_decimal(linha["porcoes_efetivas"]),
        custo_total_exato=para_decimal(linha["custo_total_exato"]),
        custo_compras=para_decimal(linha["custo_compras"]),
        preco_definido=None if linha["preco_definido"] is None else para_decimal(linha["preco_definido"]),
        aceito_em=linha["aceito_em"],
        atualizado_em=linha["atualizado_em"],
        url_receita=linha["url_receita"],
    )


def _colunas(con: sqlite3.Connection, tabela: str) -> set[str]:
    return {linha["name"] for linha in con.execute(f"PRAGMA table_info({tabela})").fetchall()}


def _migrar_esquema(con: sqlite3.Connection) -> None:
    """Adiciona colunas novas e amplia categorias/PK em bancos antigos (idempotente, dentro de transação)."""
    linha_resp = con.execute(
        "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'respostas'"
    ).fetchone()
    sql_resp = (linha_resp["sql"] or "").lower() if linha_resp is not None else ""
    if linha_resp is not None and (
        "'preferencia'" not in sql_resp or "primary key (categoria, chave)" not in sql_resp
    ):
        con.execute("DROP TABLE IF EXISTS respostas_nova")
        con.execute(
            """
            CREATE TABLE respostas_nova (
                chave TEXT NOT NULL,
                rotulo TEXT NOT NULL,
                categoria TEXT NOT NULL CHECK (categoria IN ('equipamento', 'tecnica', 'operacao', 'preferencia')),
                status TEXT NOT NULL CHECK (status IN ('sim', 'nao', 'com_ressalva')),
                frase_original TEXT NOT NULL,
                atualizado_em TEXT NOT NULL,
                PRIMARY KEY (categoria, chave)
            )
            """
        )
        con.execute(
            """
            INSERT INTO respostas_nova (chave, rotulo, categoria, status, frase_original, atualizado_em)
            SELECT chave, rotulo, categoria, status, frase_original, atualizado_em FROM respostas
            """
        )
        con.execute("DROP TABLE respostas")
        con.execute("ALTER TABLE respostas_nova RENAME TO respostas")

    if "url_receita" not in _colunas(con, "pratos"):
        con.execute("ALTER TABLE pratos ADD COLUMN url_receita TEXT")
    if "estimativa" not in _colunas(con, "compras_prato"):
        con.execute(
            "ALTER TABLE compras_prato "
            "ADD COLUMN estimativa INTEGER NOT NULL DEFAULT 0 CHECK (estimativa IN (0, 1))"
        )

    if "id" not in _colunas(con, "estoque_extra"):
        con.execute("DROP TABLE IF EXISTS estoque_extra_nova")
        con.execute(
            """
            CREATE TABLE estoque_extra_nova (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                compra_id INTEGER REFERENCES compras_prato(id) ON DELETE SET NULL,
                ingrediente TEXT NOT NULL,
                base TEXT NOT NULL CHECK (base IN ('g', 'ml', 'un')),
                quantidade TEXT NOT NULL,
                custo_unitario TEXT NOT NULL,
                origem TEXT NOT NULL,
                atualizado_em TEXT NOT NULL
            )
            """
        )
        con.execute(
            """
            INSERT INTO estoque_extra_nova (
                compra_id, ingrediente, base, quantidade, custo_unitario, origem, atualizado_em
            )
            SELECT NULL, ingrediente, base, quantidade, custo_unitario, origem, atualizado_em
            FROM estoque_extra
            """
        )
        con.execute("DROP TABLE estoque_extra")
        con.execute("ALTER TABLE estoque_extra_nova RENAME TO estoque_extra")


_VERSAO_ESQUEMA = 1
_TABELAS_ESPERADAS = frozenset(
    {
        "respostas",
        "pesos_unidade",
        "estoque_extra",
        "pratos",
        "reservas_estoque",
        "compras_prato",
        "itens_prato",
    }
)


def _esquema_ok(con: sqlite3.Connection) -> bool:
    versao = con.execute("PRAGMA user_version").fetchone()[0]
    if versao != _VERSAO_ESQUEMA:
        return False
    tabelas = {
        linha[0]
        for linha in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
    }
    return _TABELAS_ESPERADAS.issubset(tabelas)


class Estado:
    """Acesso ao banco SQLite do perfil. Cria as tabelas se ainda não existirem."""

    def __init__(self, caminho: str | Path):
        self.caminho = Path(caminho)
        if self.caminho.exists() and self._esquema_atualizado():
            return
        self.caminho.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.caminho, isolation_level=None)) as con:
            con.row_factory = sqlite3.Row
            con.execute("PRAGMA journal_mode=WAL")
            con.execute("PRAGMA foreign_keys=ON")
            con.execute("BEGIN IMMEDIATE")
            try:
                if not _esquema_ok(con):
                    for comando in _DDL.split(";"):
                        limpo = comando.strip()
                        if limpo:
                            con.execute(limpo)
                    _migrar_esquema(con)
                    con.execute(f"PRAGMA user_version = {_VERSAO_ESQUEMA}")
                con.execute("COMMIT")
            except BaseException:
                if con.in_transaction:
                    con.execute("ROLLBACK")
                raise

    def _esquema_atualizado(self) -> bool:
        try:
            with closing(sqlite3.connect(self.caminho)) as con:
                return _esquema_ok(con)
        except sqlite3.Error:
            return False

    def _conectar(self) -> sqlite3.Connection:
        con = sqlite3.connect(self.caminho)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys=ON")
        return con

    @contextmanager
    def leitura(self) -> Iterator[sqlite3.Connection]:
        """Abre uma única conexão de leitura para agrupar várias consultas."""
        con = self._conectar()
        try:
            yield con
        finally:
            con.close()

    @contextmanager
    def transacao(self) -> Iterator[sqlite3.Connection]:
        """Abre transação exclusiva (BEGIN IMMEDIATE) garantindo atomicidade em aceite/desfazer."""
        con = sqlite3.connect(self.caminho, isolation_level=None)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys=ON")
        con.execute("BEGIN IMMEDIATE")
        try:
            yield con
            con.execute("COMMIT")
        except BaseException:
            if con.in_transaction:
                con.execute("ROLLBACK")
            raise
        finally:
            con.close()

    # --- Respostas da cozinha ----------------------------------------------------------------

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
                    ON CONFLICT(categoria, chave) DO UPDATE SET
                        rotulo = excluded.rotulo,
                        status = excluded.status,
                        frase_original = excluded.frase_original,
                        atualizado_em = excluded.atualizado_em
                    """,
                    (chave, rotulo, cat.value, st.value, frase, agora),
                )
        return Resposta(chave, rotulo, cat, st, frase, agora)

    def buscar_resposta(
        self,
        item: str,
        con: sqlite3.Connection | None = None,
        *,
        categoria: str | Categoria | None = None,
        excluir_preferencia: bool = False,
    ) -> Resposta | None:
        if not str(item).strip():
            return None
        chave = normalizar_chave(item)
        if categoria is not None:
            cat = categoria if isinstance(categoria, Categoria) else Categoria(str(categoria).strip().lower())
            sql = (
                "SELECT chave, rotulo, categoria, status, frase_original, atualizado_em "
                "FROM respostas WHERE categoria = ? AND chave = ?"
            )
            params: tuple[str, ...] = (cat.value, chave)
        elif excluir_preferencia:
            sql = (
                "SELECT chave, rotulo, categoria, status, frase_original, atualizado_em "
                "FROM respostas WHERE chave = ? AND categoria != 'preferencia' LIMIT 1"
            )
            params = (chave,)
        else:
            # Prioriza restrições físicas da cozinha sobre preferência quando ambas existem.
            sql = (
                "SELECT chave, rotulo, categoria, status, frase_original, atualizado_em "
                "FROM respostas WHERE chave = ? "
                "ORDER BY CASE WHEN categoria = 'preferencia' THEN 1 ELSE 0 END LIMIT 1"
            )
            params = (chave,)
        if con is not None:
            linha = con.execute(sql, params).fetchone()
        else:
            with closing(self._conectar()) as nova_con:
                linha = nova_con.execute(sql, params).fetchone()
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

    def listar_respostas(self, con: sqlite3.Connection | None = None) -> tuple[Resposta, ...]:
        sql = (
            "SELECT chave, rotulo, categoria, status, frase_original, atualizado_em "
            "FROM respostas ORDER BY categoria, chave"
        )
        if con is not None:
            linhas = con.execute(sql).fetchall()
        else:
            with closing(self._conectar()) as nova_con:
                linhas = nova_con.execute(sql).fetchall()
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

    # --- Pesos de unidade --------------------------------------------------------------------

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

    def buscar_peso_unidade(
        self,
        ingrediente: str,
        con: sqlite3.Connection | None = None,
    ) -> PesoUnidade | None:
        nome = " ".join(str(ingrediente).split())
        if not nome:
            return None
        sql = (
            "SELECT ingrediente, peso_g, frase_original, atualizado_em "
            "FROM pesos_unidade WHERE ingrediente = ?"
        )
        if con is not None:
            linha = con.execute(sql, (nome,)).fetchone()
        else:
            with closing(self._conectar()) as nova_con:
                linha = nova_con.execute(sql, (nome,)).fetchone()
        if linha is None:
            return None
        return PesoUnidade(
            ingrediente=linha["ingrediente"],
            peso_g=para_decimal(linha["peso_g"]),
            frase_original=linha["frase_original"],
            atualizado_em=linha["atualizado_em"],
        )

    def listar_pesos_unidade(self, con: sqlite3.Connection | None = None) -> dict[str, PesoUnidade]:
        sql = (
            "SELECT ingrediente, peso_g, frase_original, atualizado_em "
            "FROM pesos_unidade ORDER BY ingrediente"
        )
        if con is not None:
            linhas = con.execute(sql).fetchall()
        else:
            with closing(self._conectar()) as nova_con:
                linhas = nova_con.execute(sql).fetchall()
        return {
            linha["ingrediente"]: PesoUnidade(
                ingrediente=linha["ingrediente"],
                peso_g=para_decimal(linha["peso_g"]),
                frase_original=linha["frase_original"],
                atualizado_em=linha["atualizado_em"],
            )
            for linha in linhas
        }

    # --- Cardápio, reservas, estoque extra e saldo (Etapa 4) ---------------------------------

    def _ler_reservas_ativas_despensa(self, con: sqlite3.Connection) -> dict[str, Decimal]:
        linhas = con.execute(
            """
            SELECT r.ingrediente, r.quantidade
            FROM reservas_estoque r
            JOIN pratos p ON p.id = r.prato_id
            WHERE p.status = 'aceito' AND r.origem = 'despensa'
            """
        ).fetchall()
        totais: dict[str, Decimal] = {}
        for linha in linhas:
            nome = linha["ingrediente"]
            totais[nome] = totais.get(nome, Decimal("0")) + para_decimal(linha["quantidade"])
        return totais

    def reservas_ativas_despensa(self, con: sqlite3.Connection | None = None) -> dict[str, Decimal]:
        if con is not None:
            return self._ler_reservas_ativas_despensa(con)
        with closing(self._conectar()) as nova_con:
            return self._ler_reservas_ativas_despensa(nova_con)

    def _ler_estoque_extra_disponivel(self, con: sqlite3.Connection) -> dict[tuple[str, str], EstoqueExtra]:
        extras = con.execute(
            "SELECT id, ingrediente, base, quantidade, custo_unitario, origem, atualizado_em "
            "FROM estoque_extra ORDER BY id ASC"
        ).fetchall()
        reservados = con.execute(
            """
            SELECT r.ingrediente, r.base, r.quantidade
            FROM reservas_estoque r
            JOIN pratos p ON p.id = r.prato_id
            WHERE p.status = 'aceito' AND r.origem = 'extra'
            """
        ).fetchall()
        res_map: dict[tuple[str, str], Decimal] = {}
        for linha in reservados:
            chave = (normalizar_chave(linha["ingrediente"]), linha["base"])
            res_map[chave] = res_map.get(chave, Decimal("0")) + para_decimal(linha["quantidade"])

        # Desconta reservas em ordem FIFO dos lotes mais antigos e agrega o saldo restante.
        agrupados: dict[tuple[str, str], dict[str, object]] = {}
        for linha in extras:
            chave = (normalizar_chave(linha["ingrediente"]), linha["base"])
            qtd_lote = para_decimal(linha["quantidade"])
            a_descontar = res_map.get(chave, Decimal("0"))
            if a_descontar > 0:
                consumido = min(qtd_lote, a_descontar)
                qtd_lote -= consumido
                res_map[chave] = a_descontar - consumido
            if qtd_lote <= 0:
                continue
            custo_lote = para_decimal(linha["custo_unitario"])
            lote_disp = LoteExtra(quantidade=qtd_lote, custo_unitario=custo_lote, origem=linha["origem"])
            bucket = agrupados.get(chave)
            if bucket is None:
                agrupados[chave] = {
                    "ingrediente": linha["ingrediente"],
                    "base": linha["base"],
                    "quantidade": qtd_lote,
                    "valor_total": qtd_lote * custo_lote,
                    "origem": linha["origem"],
                    "atualizado_em": linha["atualizado_em"],
                    "lotes": [lote_disp],
                }
            else:
                bucket["quantidade"] = bucket["quantidade"] + qtd_lote  # type: ignore[operator]
                bucket["valor_total"] = bucket["valor_total"] + qtd_lote * custo_lote  # type: ignore[operator]
                bucket["origem"] = linha["origem"]
                bucket["atualizado_em"] = linha["atualizado_em"]
                bucket["lotes"].append(lote_disp)  # type: ignore[union-attr]

        disponiveis: dict[tuple[str, str], EstoqueExtra] = {}
        for chave, bucket in agrupados.items():
            qtd_total = bucket["quantidade"]
            valor_total = bucket["valor_total"]
            lotes = bucket["lotes"]
            assert isinstance(qtd_total, Decimal) and isinstance(valor_total, Decimal)
            assert isinstance(lotes, list)
            disponiveis[chave] = EstoqueExtra(
                ingrediente=str(bucket["ingrediente"]),
                base=str(bucket["base"]),
                quantidade=qtd_total,
                custo_unitario=valor_total / qtd_total,
                origem=str(bucket["origem"]),
                atualizado_em=str(bucket["atualizado_em"]),
                lotes=tuple(lotes),
            )
        return disponiveis

    def estoque_extra_disponivel(
        self,
        con: sqlite3.Connection | None = None,
    ) -> dict[tuple[str, str], EstoqueExtra]:
        if con is not None:
            return self._ler_estoque_extra_disponivel(con)
        with closing(self._conectar()) as nova_con:
            return self._ler_estoque_extra_disponivel(nova_con)

    def _ler_saldo_disponivel(self, con: sqlite3.Connection) -> Decimal:
        linhas = con.execute(
            """
            SELECT c.preco_pacote
            FROM compras_prato c
            JOIN pratos p ON p.id = c.prato_id
            WHERE p.status = 'aceito' OR c.efetivada = 1
            """
        ).fetchall()
        gasto = sum((para_decimal(linha["preco_pacote"]) for linha in linhas), Decimal("0"))
        return orcamento_inicial() - gasto

    def saldo_disponivel(self, con: sqlite3.Connection | None = None) -> Decimal:
        if con is not None:
            return self._ler_saldo_disponivel(con)
        with closing(self._conectar()) as nova_con:
            return self._ler_saldo_disponivel(nova_con)

    def buscar_prato_aceito(self, nome: str, con: sqlite3.Connection | None = None) -> PratoAceito | None:
        if not str(nome).strip():
            return None
        chave = normalizar_chave(nome)
        sql = "SELECT * FROM pratos WHERE chave = ? AND status = 'aceito'"
        if con is not None:
            linha = con.execute(sql, (chave,)).fetchone()
            return None if linha is None else _row_para_prato(linha)
        with closing(self._conectar()) as nova_con:
            linha = nova_con.execute(sql, (chave,)).fetchone()
            return None if linha is None else _row_para_prato(linha)

    def listar_pratos_aceitos(self, con: sqlite3.Connection | None = None) -> tuple[PratoAceito, ...]:
        sql = "SELECT * FROM pratos WHERE status = 'aceito' ORDER BY id"
        if con is not None:
            return tuple(_row_para_prato(linha) for linha in con.execute(sql).fetchall())
        with closing(self._conectar()) as nova_con:
            return tuple(_row_para_prato(linha) for linha in nova_con.execute(sql).fetchall())

    def adicionar_estoque_extra(
        self,
        con: sqlite3.Connection,
        ingrediente: str,
        base: str,
        quantidade: Decimal,
        custo_unitario: Decimal,
        origem: str,
        *,
        compra_id: int | None = None,
    ) -> None:
        if quantidade <= 0:
            return
        agora = _agora_utc()
        chave_norm = normalizar_chave(ingrediente)
        con.execute(
            """
            INSERT INTO estoque_extra (
                compra_id, ingrediente, base, quantidade, custo_unitario, origem, atualizado_em
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (compra_id, chave_norm, base, str(quantidade), str(custo_unitario), origem, agora),
        )

    def remover_estoque_extra(
        self,
        con: sqlite3.Connection,
        ingrediente: str,
        base: str,
        quantidade: Decimal,
        *,
        compra_id: int,
    ) -> None:
        del ingrediente, base, quantidade
        con.execute("DELETE FROM estoque_extra WHERE compra_id = ?", (compra_id,))

    def pratos_dependentes_de_extra(
        self,
        con: sqlite3.Connection,
        ingrediente: str,
        base: str,
        excluir_prato_id: int,
    ) -> list[str]:
        chave_norm = normalizar_chave(ingrediente)
        linhas = con.execute(
            """
            SELECT DISTINCT p.nome
            FROM reservas_estoque r
            JOIN pratos p ON p.id = r.prato_id
            WHERE p.status = 'aceito' AND r.origem = 'extra'
              AND r.ingrediente = ? AND r.base = ? AND p.id != ?
            ORDER BY p.nome
            """,
            (chave_norm, base, excluir_prato_id),
        ).fetchall()
        return [linha["nome"] for linha in linhas]

    def lote_em_uso(
        self,
        con: sqlite3.Connection,
        compra_id: int,
        ingrediente: str,
        base: str,
    ) -> bool:
        """Retorna True se reservas ativas de `extra` já atingem (FIFO) o lote de `compra_id`."""
        chave_norm = normalizar_chave(ingrediente)
        lotes = con.execute(
            "SELECT compra_id, quantidade FROM estoque_extra "
            "WHERE ingrediente = ? AND base = ? ORDER BY id ASC",
            (chave_norm, base),
        ).fetchall()
        reservas = con.execute(
            """
            SELECT r.quantidade
            FROM reservas_estoque r
            JOIN pratos p ON p.id = r.prato_id
            WHERE p.status = 'aceito' AND r.origem = 'extra'
              AND r.ingrediente = ? AND r.base = ?
            """,
            (chave_norm, base),
        ).fetchall()
        total_reservado = sum((para_decimal(r["quantidade"]) for r in reservas), Decimal("0"))
        if total_reservado <= 0:
            return False
        acumulado = Decimal("0")
        for lote in lotes:
            if lote["compra_id"] == compra_id:
                return total_reservado > acumulado
            acumulado += para_decimal(lote["quantidade"])
        return False

    def definir_preco_prato(self, nome: str, preco: Decimal) -> PratoAceito | None:
        if not isinstance(preco, Decimal):
            raise TypeError(f"preco precisa ser Decimal, e veio {type(preco).__name__}")
        chave = normalizar_chave(nome)
        agora = _agora_utc()
        with self.transacao() as con:
            cur = con.execute(
                "UPDATE pratos SET preco_definido = ?, atualizado_em = ? WHERE chave = ? AND status = 'aceito'",
                (str(preco), agora, chave),
            )
            if cur.rowcount == 0:
                return None
            linha = con.execute("SELECT * FROM pratos WHERE chave = ? AND status = 'aceito'", (chave,)).fetchone()
            return _row_para_prato(linha)

    def reservas_do_prato(self, con: sqlite3.Connection, prato_id: int) -> tuple[ReservaEstoque, ...]:
        linhas = con.execute(
            "SELECT id, prato_id, origem, ingrediente, base, quantidade FROM reservas_estoque WHERE prato_id = ?",
            (prato_id,),
        ).fetchall()
        return tuple(
            ReservaEstoque(
                id=linha["id"],
                prato_id=linha["prato_id"],
                origem=linha["origem"],
                ingrediente=linha["ingrediente"],
                base=linha["base"],
                quantidade=para_decimal(linha["quantidade"]),
            )
            for linha in linhas
        )

    def compras_do_prato(self, con: sqlite3.Connection | None, prato_id: int) -> tuple[CompraPrato, ...]:
        sql = """
            SELECT id, prato_id, ingrediente, base, quantidade_pacote, quantidade_usada,
                   sobra, preco_pacote, custo_unitario, efetivada, estimativa
            FROM compras_prato WHERE prato_id = ?
        """
        if con is not None:
            linhas = con.execute(sql, (prato_id,)).fetchall()
        else:
            with closing(self._conectar()) as nova_con:
                linhas = nova_con.execute(sql, (prato_id,)).fetchall()
        return tuple(
            CompraPrato(
                id=linha["id"],
                prato_id=linha["prato_id"],
                ingrediente=linha["ingrediente"],
                base=linha["base"],
                quantidade_pacote=para_decimal(linha["quantidade_pacote"]),
                quantidade_usada=para_decimal(linha["quantidade_usada"]),
                sobra=para_decimal(linha["sobra"]),
                preco_pacote=para_decimal(linha["preco_pacote"]),
                custo_unitario=para_decimal(linha["custo_unitario"]),
                efetivada=bool(linha["efetivada"]),
                estimativa=bool(linha["estimativa"]),
            )
            for linha in linhas
        )

    def inserir_prato_aceito(
        self,
        con: sqlite3.Connection,
        *,
        chave: str,
        nome: str,
        porcoes_receita: Decimal,
        porcoes_delivery: Decimal | None,
        porcoes_efetivas: Decimal,
        custo_total_exato: Decimal,
        custo_compras: Decimal,
        url_receita: str | None,
    ) -> int:
        agora = _agora_utc()
        cur = con.execute(
            """
            INSERT INTO pratos (
                chave, nome, status, porcoes_receita, porcoes_delivery, porcoes_efetivas,
                custo_total_exato, custo_compras, preco_definido, url_receita, aceito_em, atualizado_em
            ) VALUES (?, ?, 'aceito', ?, ?, ?, ?, ?, NULL, ?, ?, ?)
            """,
            (
                chave,
                nome,
                str(porcoes_receita),
                None if porcoes_delivery is None else str(porcoes_delivery),
                str(porcoes_efetivas),
                str(custo_total_exato),
                str(custo_compras),
                url_receita,
                agora,
                agora,
            ),
        )
        assert cur.lastrowid is not None
        return int(cur.lastrowid)

    def registrar_reserva(
        self,
        con: sqlite3.Connection,
        *,
        prato_id: int,
        origem: str,
        ingrediente: str,
        base: str,
        quantidade: Decimal,
    ) -> None:
        con.execute(
            """
            INSERT INTO reservas_estoque (prato_id, origem, ingrediente, base, quantidade)
            VALUES (?, ?, ?, ?, ?)
            """,
            (prato_id, origem, ingrediente, base, str(quantidade)),
        )

    def registrar_item_prato(
        self,
        con: sqlite3.Connection,
        *,
        prato_id: int,
        ingrediente: str,
        origem: str,
        quantidade: Decimal,
        base: str,
        custo_unitario: Decimal,
        subtotal_exato: Decimal,
    ) -> None:
        con.execute(
            """
            INSERT INTO itens_prato (
                prato_id, ingrediente, origem, quantidade, base, custo_unitario, subtotal_exato
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (prato_id, ingrediente, origem, str(quantidade), base, str(custo_unitario), str(subtotal_exato)),
        )

    def registrar_compra_prato(
        self,
        con: sqlite3.Connection,
        *,
        prato_id: int,
        ingrediente: str,
        base: str,
        quantidade_pacote: Decimal,
        quantidade_usada: Decimal,
        sobra: Decimal,
        preco_pacote: Decimal,
        custo_unitario: Decimal,
        estimativa: bool,
    ) -> int:
        cur = con.execute(
            """
            INSERT INTO compras_prato (
                prato_id, ingrediente, base, quantidade_pacote, quantidade_usada,
                sobra, preco_pacote, custo_unitario, efetivada, estimativa
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
            """,
            (
                prato_id,
                ingrediente,
                base,
                str(quantidade_pacote),
                str(quantidade_usada),
                str(sobra),
                str(preco_pacote),
                str(custo_unitario),
                1 if estimativa else 0,
            ),
        )
        assert cur.lastrowid is not None
        return int(cur.lastrowid)

    def efetivar_compra_prato(self, con: sqlite3.Connection, compra_id: int) -> None:
        con.execute("UPDATE compras_prato SET efetivada = 1 WHERE id = ?", (compra_id,))

    def marcar_prato_desfeito(self, con: sqlite3.Connection, prato_id: int) -> None:
        con.execute("DELETE FROM reservas_estoque WHERE prato_id = ?", (prato_id,))
        con.execute(
            "UPDATE pratos SET status = 'desfeito', atualizado_em = ? WHERE id = ?",
            (_agora_utc(), prato_id),
        )

    def itens_do_prato(self, con: sqlite3.Connection | None, prato_id: int) -> tuple[ItemPrato, ...]:
        sql = """
            SELECT id, prato_id, ingrediente, origem, quantidade, base, custo_unitario, subtotal_exato
            FROM itens_prato WHERE prato_id = ? ORDER BY id
        """
        if con is not None:
            linhas = con.execute(sql, (prato_id,)).fetchall()
        else:
            with closing(self._conectar()) as nova_con:
                linhas = nova_con.execute(sql, (prato_id,)).fetchall()
        return tuple(
            ItemPrato(
                id=linha["id"],
                prato_id=linha["prato_id"],
                ingrediente=linha["ingrediente"],
                origem=linha["origem"],
                quantidade=para_decimal(linha["quantidade"]),
                base=linha["base"],
                custo_unitario=para_decimal(linha["custo_unitario"]),
                subtotal_exato=para_decimal(linha["subtotal_exato"]),
            )
            for linha in linhas
        )
