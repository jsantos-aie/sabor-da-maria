"""Persistência no SQLite: respostas da Dona Maria e pesos informados para itens por unidade."""

from decimal import Decimal
import sqlite3

import pytest

from sabor.estado import Categoria, Estado, StatusResposta, normalizar_chave


def test_normalizar_chave_remove_acento_maiuscula_e_espaco_extra():
    assert normalizar_chave("  Forno   Elétrico ") == "forno eletrico"
    assert normalizar_chave("Gás") == "gas"
    with pytest.raises(ValueError):
        normalizar_chave("   ")


def test_resposta_nao_perguntada_e_none_e_diferente_de_nao(tmp_path):
    banco = tmp_path / "local" / "sabor.db"
    estado = Estado(banco)
    assert estado.buscar_resposta("forno") is None

    estado.registrar_resposta("equipamento", "Forno", "nao", "Não tenho forno.")
    resp = estado.buscar_resposta("forno")
    assert resp is not None
    assert resp.status is StatusResposta.NAO
    assert resp.categoria is Categoria.EQUIPAMENTO
    assert resp.rotulo == "Forno"
    assert resp.frase_original == "Não tenho forno."


def test_resposta_com_ressalva_e_upsert_com_normalizacao(tmp_path):
    banco = tmp_path / "sabor.db"
    estado = Estado(banco)
    estado.registrar_resposta(
        Categoria.EQUIPAMENTO,
        "Forno",
        StatusResposta.COM_RESSALVA,
        "Tenho forno, mas às vezes apaga.",
    )
    resp = estado.buscar_resposta("FORNO")
    assert resp is not None
    assert resp.status is StatusResposta.COM_RESSALVA
    assert resp.frase_original == "Tenho forno, mas às vezes apaga."

    estado.registrar_resposta("equipamento", "forno", "sim", "Troquei o forno, agora funciona bem.")
    atualizada = estado.buscar_resposta("forno")
    assert atualizada is not None
    assert atualizada.status is StatusResposta.SIM
    assert atualizada.frase_original == "Troquei o forno, agora funciona bem."
    assert len(estado.listar_respostas()) == 1


@pytest.mark.parametrize(
    ("categoria", "item", "status", "frase"),
    [
        ("invalida", "forno", "sim", "Tenho."),
        ("equipamento", "   ", "sim", "Tenho."),
        ("equipamento", "forno", "talvez", "Não sei."),
        ("equipamento", "forno", "sim", "   "),
    ],
)
def test_resposta_invalida_e_rejeitada(tmp_path, categoria, item, status, frase):
    estado = Estado(tmp_path / "sabor.db")
    with pytest.raises(ValueError):
        estado.registrar_resposta(categoria, item, status, frase)


def test_peso_unidade_salva_como_texto_exato_em_decimal_e_sobrevive_reabertura(tmp_path):
    banco = tmp_path / "local" / "sabor.db"
    estado = Estado(banco)
    salvo = estado.registrar_peso_unidade(
        "Cobertura de chocolate",
        Decimal("1000.5"),
        "A embalagem tem 1,0005 kg.",
    )
    assert salvo.peso_g == Decimal("1000.5")

    # Confirma que no SQLite está salvo como TEXT (nunca REAL/float).
    with sqlite3.connect(banco) as con:
        tipo, valor = con.execute(
            "SELECT typeof(peso_g), peso_g FROM pesos_unidade WHERE ingrediente = ?",
            ("Cobertura de chocolate",),
        ).fetchone()
    assert tipo == "text"
    assert valor == "1000.5"

    # Reabre o banco em outra instância.
    reaberto = Estado(banco)
    lido = reaberto.buscar_peso_unidade("Cobertura de chocolate")
    assert lido is not None
    assert type(lido.peso_g) is Decimal
    assert lido.peso_g == Decimal("1000.5")
    assert lido.frase_original == "A embalagem tem 1,0005 kg."
    assert "Cobertura de chocolate" in reaberto.listar_pesos_unidade()


def test_peso_unidade_atualiza_em_upsert(tmp_path):
    banco = tmp_path / "sabor.db"
    estado = Estado(banco)
    estado.registrar_peso_unidade("Cobertura de chocolate", Decimal("1000"), "Tem 1 kg.")
    estado.registrar_peso_unidade("Cobertura de chocolate", Decimal("500"), "Comprei outra de 500 g.")
    lido = estado.buscar_peso_unidade("Cobertura de chocolate")
    assert lido is not None
    assert lido.peso_g == Decimal("500")
    assert lido.frase_original == "Comprei outra de 500 g."


@pytest.mark.parametrize("peso", [1000, 1000.0, Decimal("0"), Decimal("-10")])
def test_peso_unidade_exige_decimal_positivo(tmp_path, peso):
    estado = Estado(tmp_path / "sabor.db")
    with pytest.raises((TypeError, ValueError)):
        estado.registrar_peso_unidade("Cobertura de chocolate", peso, "Peso qualquer.")


def test_peso_unidade_rejeita_ingrediente_ou_frase_vazios(tmp_path):
    estado = Estado(tmp_path / "sabor.db")
    with pytest.raises(ValueError):
        estado.registrar_peso_unidade("  ", Decimal("100"), "Tem 100 g.")
    with pytest.raises(ValueError):
        estado.registrar_peso_unidade("Cobertura de chocolate", Decimal("100"), "  ")


def test_migracao_idempotente_adiciona_url_receita_e_estimativa(tmp_path):
    banco = tmp_path / "legado.db"
    with sqlite3.connect(banco) as con:
        con.executescript(
            """
            CREATE TABLE pratos (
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
                aceito_em TEXT NOT NULL,
                atualizado_em TEXT NOT NULL
            );
            CREATE TABLE compras_prato (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                prato_id INTEGER NOT NULL REFERENCES pratos(id) ON DELETE CASCADE,
                ingrediente TEXT NOT NULL,
                base TEXT NOT NULL CHECK (base IN ('g', 'ml', 'un')),
                quantidade_pacote TEXT NOT NULL,
                quantidade_usada TEXT NOT NULL,
                sobra TEXT NOT NULL,
                preco_pacote TEXT NOT NULL,
                custo_unitario TEXT NOT NULL,
                efetivada INTEGER NOT NULL DEFAULT 0 CHECK (efetivada IN (0, 1))
            );
            INSERT INTO pratos (
                chave, nome, status, porcoes_receita, porcoes_delivery, porcoes_efetivas,
                custo_total_exato, custo_compras, preco_definido, aceito_em, atualizado_em
            ) VALUES (
                'frango', 'Frango', 'aceito', '4', NULL, '4',
                '10.00', '5.00', NULL, '2026-12-26T00:00:00+00:00', '2026-12-26T00:00:00+00:00'
            );
            INSERT INTO compras_prato (
                prato_id, ingrediente, base, quantidade_pacote, quantidade_usada,
                sobra, preco_pacote, custo_unitario, efetivada
            ) VALUES (
                1, 'creme de leite', 'g', '200', '200', '0', '5.00', '0.025', 0
            );
            """
        )

    estado = Estado(banco)
    prato = estado.buscar_prato_aceito("Frango")
    assert prato is not None
    assert prato.url_receita is None
    compras = estado.compras_do_prato(None, prato.id)
    assert len(compras) == 1
    assert compras[0].estimativa is False

    # Reabrir novamente continua seguro e idempotente.
    estado2 = Estado(banco)
    assert estado2.buscar_prato_aceito("Frango") is not None


def test_preferencia_salva_e_migracao_de_tabela_respostas_antiga(tmp_path):
    banco = tmp_path / "respostas_legado.db"
    with sqlite3.connect(banco) as con:
        con.executescript(
            """
            CREATE TABLE respostas (
                chave TEXT PRIMARY KEY,
                rotulo TEXT NOT NULL,
                categoria TEXT NOT NULL CHECK (categoria IN ('equipamento', 'tecnica', 'operacao')),
                status TEXT NOT NULL CHECK (status IN ('sim', 'nao', 'com_ressalva')),
                frase_original TEXT NOT NULL,
                atualizado_em TEXT NOT NULL
            );
            INSERT INTO respostas (chave, rotulo, categoria, status, frase_original, atualizado_em)
            VALUES ('fogao', 'fogão', 'equipamento', 'sim', 'Tenho fogão.', '2026-12-26T00:00:00+00:00');
            """
        )

    estado = Estado(banco)
    fogao = estado.buscar_resposta("fogão")
    assert fogao is not None
    assert fogao.categoria is Categoria.EQUIPAMENTO

    pref = estado.registrar_resposta("preferencia", "fritura", "nao", "Não gosto de fazer fritura.")
    assert pref.categoria is Categoria.PREFERENCIA
    assert pref.status is StatusResposta.NAO

    lida = estado.buscar_resposta("fritura")
    assert lida is not None
    assert lida.categoria is Categoria.PREFERENCIA
    assert lida.frase_original == "Não gosto de fazer fritura."
    assert len(estado.listar_respostas()) == 2

    # Idempotente ao reabrir.
    reaberto = Estado(banco)
    assert len(reaberto.listar_respostas()) == 2


def test_orcamento_inicial_pode_ser_configurado_por_variavel_de_ambiente(tmp_path, monkeypatch):
    estado = Estado(tmp_path / "sabor.db")
    monkeypatch.setenv("SABOR_ORCAMENTO", "150.00")
    assert estado.saldo_disponivel() == Decimal("150.00")

    monkeypatch.setenv("SABOR_ORCAMENTO", "abc")
    with pytest.raises(ValueError, match="SABOR_ORCAMENTO"):
        estado.saldo_disponivel()

    monkeypatch.setenv("SABOR_ORCAMENTO", "-10")
    with pytest.raises(ValueError, match="negativo"):
        estado.saldo_disponivel()


def test_estoque_extra_em_lotes_preserva_custo_exato_ao_desfazer(tmp_path):
    banco = tmp_path / "sabor.db"
    estado = Estado(banco)
    with estado.transacao() as con:
        p1 = estado.inserir_prato_aceito(
            con,
            chave="prato a",
            nome="Prato A",
            porcoes_receita=Decimal("2"),
            porcoes_delivery=None,
            porcoes_efetivas=Decimal("2"),
            custo_total_exato=Decimal("4.00"),
            custo_compras=Decimal("10.00"),
            url_receita=None,
        )
        c1 = estado.registrar_compra_prato(
            con,
            prato_id=p1,
            ingrediente="creme de leite",
            base="g",
            quantidade_pacote=Decimal("500"),
            quantidade_usada=Decimal("200"),
            sobra=Decimal("300"),
            preco_pacote=Decimal("10.00"),
            custo_unitario=Decimal("0.02"),
            estimativa=False,
        )
        estado.adicionar_estoque_extra(
            con, "creme de leite", "g", Decimal("300"), Decimal("0.02"), "sobra de Prato A", compra_id=c1
        )
        p2 = estado.inserir_prato_aceito(
            con,
            chave="prato b",
            nome="Prato B",
            porcoes_receita=Decimal("2"),
            porcoes_delivery=None,
            porcoes_efetivas=Decimal("2"),
            custo_total_exato=Decimal("4.00"),
            custo_compras=Decimal("12.00"),
            url_receita=None,
        )
        c2 = estado.registrar_compra_prato(
            con,
            prato_id=p2,
            ingrediente="creme de leite",
            base="g",
            quantidade_pacote=Decimal("300"),
            quantidade_usada=Decimal("100"),
            sobra=Decimal("200"),
            preco_pacote=Decimal("12.00"),
            custo_unitario=Decimal("0.04"),
            estimativa=False,
        )
        estado.adicionar_estoque_extra(
            con, "creme de leite", "g", Decimal("200"), Decimal("0.04"), "sobra de Prato B", compra_id=c2
        )

    combinado = estado.estoque_extra_disponivel()[("creme de leite", "g")]
    assert combinado.quantidade == Decimal("500")
    assert combinado.custo_unitario == Decimal("0.028")

    with estado.transacao() as con:
        estado.remover_estoque_extra(
            con, "creme de leite", "g", Decimal("200"), compra_id=c2
        )

    restante = estado.estoque_extra_disponivel()[("creme de leite", "g")]
    assert restante.quantidade == Decimal("300")
    assert restante.custo_unitario == Decimal("0.02")


def test_migracao_idempotente_estoque_extra_legado(tmp_path):
    banco = tmp_path / "extra_legado.db"
    with sqlite3.connect(banco) as con:
        con.executescript(
            """
            CREATE TABLE estoque_extra (
                ingrediente TEXT NOT NULL,
                base TEXT NOT NULL CHECK (base IN ('g', 'ml', 'un')),
                quantidade TEXT NOT NULL,
                custo_unitario TEXT NOT NULL,
                origem TEXT NOT NULL,
                atualizado_em TEXT NOT NULL,
                PRIMARY KEY (ingrediente, base)
            );
            INSERT INTO estoque_extra (ingrediente, base, quantidade, custo_unitario, origem, atualizado_em)
            VALUES ('creme de leite', 'g', '300', '0.02', 'sobra antiga', '2026-12-26T00:00:00+00:00');
            """
        )

    estado = Estado(banco)
    with sqlite3.connect(banco) as con:
        colunas = {linha[1] for linha in con.execute("PRAGMA table_info(estoque_extra)").fetchall()}
    assert {"id", "compra_id", "ingrediente", "base", "quantidade", "custo_unitario"} <= colunas

    extras = estado.estoque_extra_disponivel()
    assert ("creme de leite", "g") in extras
    assert extras[("creme de leite", "g")].quantidade == Decimal("300")
    assert extras[("creme de leite", "g")].custo_unitario == Decimal("0.02")

    # Reabrir continua idempotente.
    reaberto = Estado(banco)
    assert reaberto.estoque_extra_disponivel()[("creme de leite", "g")].quantidade == Decimal("300")


def test_respostas_pk_composta_separa_equipamento_e_preferencia(tmp_path):
    banco = tmp_path / "pk_antiga.db"
    with sqlite3.connect(banco) as con:
        con.executescript(
            """
            CREATE TABLE respostas (
                chave TEXT PRIMARY KEY,
                rotulo TEXT NOT NULL,
                categoria TEXT NOT NULL CHECK (categoria IN ('equipamento', 'tecnica', 'operacao', 'preferencia')),
                status TEXT NOT NULL CHECK (status IN ('sim', 'nao', 'com_ressalva')),
                frase_original TEXT NOT NULL,
                atualizado_em TEXT NOT NULL
            );
            INSERT INTO respostas VALUES ('forno', 'forno', 'equipamento', 'sim', 'Tenho forno.', '2026-12-26T00:00:00+00:00');
            """
        )

    estado = Estado(banco)
    estado.registrar_resposta("preferencia", "forno", "nao", "Prefiro evitar forno hoje.")

    equip = estado.buscar_resposta("forno", categoria="equipamento")
    pref = estado.buscar_resposta("forno", categoria="preferencia")
    assert equip is not None and equip.status.value == "sim"
    assert pref is not None and pref.status.value == "nao"
    # Sem categoria explícita, prioriza restrição física da cozinha.
    geral = estado.buscar_resposta("forno")
    assert geral is not None and geral.categoria.value == "equipamento"


def test_estado_reabertura_nao_refaz_ddl_e_recriacao_no_mesmo_path_funciona(tmp_path):
    banco = tmp_path / "sabor.db"
    estado = Estado(banco)
    with sqlite3.connect(banco) as con:
        assert con.execute("PRAGMA user_version").fetchone()[0] == 1
    estado.registrar_resposta("equipamento", "fogão", "sim", "Tenho fogão.")

    # Reabrir mantém estado e versão sem erro.
    reaberto = Estado(banco)
    assert reaberto.buscar_resposta("fogão") is not None

    # Apagar e recriar no mesmo path não é enganado por cache de memória.
    for sufixo in ("", "-wal", "-shm"):
        p = tmp_path / f"sabor.db{sufixo}"
        if p.exists():
            p.unlink()
    recriado = Estado(banco)
    assert recriado.buscar_resposta("fogão") is None
    with sqlite3.connect(banco) as con:
        assert con.execute("PRAGMA user_version").fetchone()[0] == 1

