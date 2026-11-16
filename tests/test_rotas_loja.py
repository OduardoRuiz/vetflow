"""
Testes das rotas do painel da loja (rotas/loja.py): login de admin, codigos
HTTP, e que cada rota chama o servico certo. Banco em memoria; o relogio e o
envio de WhatsApp sao travados/falsos.
"""

from datetime import date, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app import relogio
from app.db import get_db
from app.main import app
from app.models import Pedidos
from app.seguranca import criar_token
from app.servicos import recorrencias
from app.servicos.usuarios import criar_usuario
from app.whatsapp import cliente_evolution

AGORA = datetime(2026, 11, 16, 12, 0)


@pytest.fixture
def client(engine, monkeypatch):
    def _get_db_teste():
        db = Session(bind=engine)
        try:
            yield db
        finally:
            db.close()

    monkeypatch.setattr(relogio, "agora_local", lambda: AGORA)
    app.dependency_overrides[get_db] = _get_db_teste
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def h(db):
    admin = criar_usuario(db, "Admin", "admin@vet.com", "senha123", "admin")
    return {"Authorization": f"Bearer {criar_token(admin.id, 'admin', AGORA)}"}


@pytest.fixture
def h_atendente(db):
    u = criar_usuario(db, "Ana", "ana@vet.com", "senha123", "atendente")
    return {"Authorization": f"Bearer {criar_token(u.id, 'atendente', AGORA)}"}


def test_sem_login_401_e_atendente_403(client, h_atendente):
    for metodo, rota in (("get", "/produtos"), ("get", "/pedidos"), ("get", "/recorrencias"),
                         ("post", "/recorrencias/rodar"), ("get", "/relatorios/resumo")):
        assert getattr(client, metodo)(rota).status_code == 401
        assert getattr(client, metodo)(rota, headers=h_atendente).status_code == 403


def test_crud_de_produto(client, h):
    r = client.post("/produtos", headers=h, json={"nome": "Premier Gatos", "categoria": "racao",
                                                  "unidade": "7,5 kg", "preco_centavos": 15990, "estoque": 4})
    assert r.status_code == 201
    pid = r.json()["id"]
    assert client.patch(f"/produtos/{pid}", headers=h, json={"estoque": 12}).json()["estoque"] == 12
    assert client.patch(f"/produtos/{pid}", headers=h, json={"estoque": -1}).status_code == 422
    assert client.post(f"/produtos/{pid}/desativar", headers=h).json()["ativo"] is False
    assert client.get("/produtos", headers=h).json() == []
    assert client.post(f"/produtos/{pid}/reativar", headers=h).json()["ativo"] is True
    assert client.patch("/produtos/999", headers=h, json={"estoque": 1}).status_code == 404
    assert client.post("/produtos", headers=h, json={"nome": "X", "categoria": "brinquedo",
                                                     "preco_centavos": 1}).status_code == 422


def test_pedido_pelo_painel_status_e_cancelar(client, h, loja):
    corpo = {"cliente_id": loja.cliente.id, "itens": [{"produto_id": loja.racao.id, "quantidade": 2}],
             "entrega_tipo": "entrega", "endereco_id": loja.endereco.id}
    r = client.post("/pedidos", headers=h, json=corpo)
    assert r.status_code == 201
    p = r.json()
    assert (p["origem"], p["total_centavos"], p["criado_em"]) == ("painel", 37980, "2026-11-16 12:00")

    assert client.post(f"/pedidos/{p['id']}/status", headers=h, json={"status": "pronto"}).status_code == 409
    assert client.post(f"/pedidos/{p['id']}/status", headers=h, json={"status": "confirmado"}).json()["status"] \
        == "confirmado"
    assert client.post(f"/pedidos/{p['id']}/status", headers=h, json={"status": "cancelado"}).status_code == 422
    assert client.post(f"/pedidos/{p['id']}/cancelar", headers=h).json()["status"] == "cancelado"
    assert client.post(f"/pedidos/{p['id']}/cancelar", headers=h).status_code == 409
    racao = next(x for x in client.get("/produtos", headers=h).json() if x["id"] == loja.racao.id)
    assert racao["estoque"] == 10   # estoque voltou
    assert [x["id"] for x in client.get("/pedidos?status=cancelado", headers=h).json()] == [p["id"]]
    assert client.get("/pedidos?abertos=true", headers=h).json() == []


def test_pedido_erros_de_negocio_viram_http(client, h, loja):
    base = {"cliente_id": loja.cliente.id, "entrega_tipo": "retirada"}
    assert client.post("/pedidos", headers=h, json={**base, "itens": [
        {"produto_id": loja.areia.id, "quantidade": 3}]}).status_code == 409          # estoque
    assert client.post("/pedidos", headers=h, json={**base, "itens": []}).status_code == 422
    assert client.post("/pedidos", headers=h, json={**base, "entrega_tipo": "entrega", "itens": [
        {"produto_id": loja.racao.id, "quantidade": 1}]}).status_code == 422          # sem endereco
    assert client.post("/pedidos", headers=h, json={**base, "itens": [
        {"produto_id": 999, "quantidade": 1}]}).status_code == 404
    assert client.post("/pedidos/999/cancelar", headers=h).status_code == 404


def test_recorrencias_painel_antecipar_e_rodar(client, h, db, loja, monkeypatch):
    enviados = []
    monkeypatch.setattr(cliente_evolution, "enviar_texto", lambda tel, txt: enviados.append(tel))
    rec = recorrencias.criar_recorrencia(db, loja.cliente.id, loja.racao.id, 1, 30, "retirada", None, AGORA)
    assert [r["id"] for r in client.get("/recorrencias", headers=h).json()] == [rec.id]

    assert client.post("/recorrencias/rodar", headers=h).json() == {"enviados": 0, "pulados": 0, "falhas": 0}
    assert client.post(f"/recorrencias/{rec.id}/antecipar", headers=h).json()["proxima_data"] == "2026-11-16"
    assert client.get("/relatorios/resumo", headers=h).json()["recorrencias_vencidas"] == 1
    assert client.post("/recorrencias/rodar", headers=h).json() == {"enviados": 1, "pulados": 0, "falhas": 0}
    assert enviados == [loja.cliente.telefone]

    assert client.post(f"/recorrencias/{rec.id}/pausar", headers=h).json()["ativa"] is False
    assert client.get("/recorrencias", headers=h).json() == []
    assert client.post(f"/recorrencias/{rec.id}/reativar", headers=h).json()["ativa"] is True
    assert client.post("/recorrencias/999/pausar", headers=h).status_code == 404


def test_relatorio_de_vendas_e_resumo(client, h, db, loja):
    from app.schemas import ItemPedidoEntrada
    from app.servicos.pedidos import criar_pedido
    criar_pedido(db, loja.cliente.id, [ItemPedidoEntrada(produto_id=loja.racao.id, quantidade=1)],
                 "retirada", None, "whatsapp", AGORA)
    r = client.get("/relatorios/vendas?inicio=2026-11-01&fim=2026-11-30", headers=h).json()
    assert (r["total_centavos"], r["pedidos"], r["por_dia"]) == (18990, 1, [{"dia": "2026-11-16",
                                                                             "total_centavos": 18990}])
    assert client.get("/relatorios/vendas?inicio=2026-11-30&fim=2026-11-01", headers=h).status_code == 422
    resumo = client.get("/relatorios/resumo", headers=h).json()
    assert (resumo["pedidos_abertos"], resumo["vendas_mes_centavos"]) == (1, 18990)


def test_painel_e_servido_em_painel(client):
    assert client.get("/painel/").status_code == 200
    assert client.get("/", follow_redirects=False).headers["location"] == "/painel/"
