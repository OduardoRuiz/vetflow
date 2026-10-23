"""
Teste simples que sobe o app e chama /saude
"""

from fastapi.testclient import TestClient
from app.main import app


def test_rota_saude():
    """Testa se a rota /saude retornar status ok"""
    client = TestClient(app)
    response = client.get("/saude")
    
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
