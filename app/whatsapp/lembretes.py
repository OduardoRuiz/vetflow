"""
Rotina da recompra: manda o lembrete pelo WhatsApp para cada recorrencia
vencida e deixa a conversa esperando o "sim" (mesmo fluxo de confirmacao do
bot). Roda todo dia pelo agendador (app/agendador.py) e pelo botao
"Rodar recompras agora" do painel.

Regras: so clientes que aceitam lembretes (o servico ja filtra); nao atropela
uma conversa que esta no meio de outra confirmacao ou do cadastro (tenta de
novo na proxima rodada); a proxima_data avanca assim que o lembrete sai.
"""

from datetime import datetime

from sqlalchemy.orm import Session

from app.ia.comum import PEDIDO_SIM_NAO, formatar_reais
from app.schemas import RecorrenciaDetalhe, ResultadoLembretes
from app.servicos.clientes import obter_cliente
from app.servicos.conversas import ETAPA_HUMANO, em_atendimento_humano, obter_ou_criar_conversa, salvar_conversa
from app.servicos.mensagens import registrar_saida
from app.servicos.recorrencias import avancar_recorrencia, listar_vencidas
from app.whatsapp import cliente_evolution

ETAPAS_LIVRES = ("inicio", "livre")


def montar_lembrete(rec: RecorrenciaDetalhe, primeiro_nome: str) -> str:
    """Texto do lembrete (montado pelo codigo, nunca pela IA)."""
    unidade = f" ({rec.produto_unidade})" if rec.produto_unidade else ""
    do_pet = f" do {rec.pet_nome}" if rec.pet_nome else ""
    entrega = "entrega no seu endereço" if rec.entrega_tipo == "entrega" else "retirada na loja"
    total = formatar_reais(rec.preco_unit_centavos * rec.quantidade)
    return (
        f"Oi, {primeiro_nome}! 🐾 Está na hora de repor{do_pet}:\n"
        f"• {rec.quantidade}x {rec.produto_nome}{unidade}\n"
        f"• Total: {total} ({entrega})\n\n"
        f"Faço o pedido? {PEDIDO_SIM_NAO}\n"
        "_Para não receber mais lembretes, responda *parar*._"
    )


def enviar_lembrete(db: Session, rec: RecorrenciaDetalhe, agora: datetime) -> str:
    """Envia um lembrete. Devolve 'enviado', 'pulado' (conversa ocupada) ou 'falha' (WhatsApp)."""
    cliente = obter_cliente(db, rec.cliente_id)
    conversa = obter_ou_criar_conversa(db, cliente.telefone, agora)
    # Atendimento humano com prazo vencido conta como livre (senao os lembretes parariam para sempre)
    humano_vencido = conversa.etapa == ETAPA_HUMANO and not em_atendimento_humano(conversa, agora)
    if conversa.etapa not in ETAPAS_LIVRES and not humano_vencido:
        return "pulado"
    texto = montar_lembrete(rec, cliente.nome.split()[0])
    try:
        cliente_evolution.enviar_texto(cliente.telefone, texto)
    except cliente_evolution.ErroEnvioWhatsApp as erro:
        print(f"[lembretes] falha ao enviar (recorrencia {rec.id}): {erro}")
        return "falha"
    pendente = {"acao": "pedido_recorrencia", "args": {"recorrencia_id": rec.id}}
    salvar_conversa(db, conversa, "confirmar", {"pendente": pendente}, agora, cliente_id=cliente.id)
    avancar_recorrencia(db, rec.id, agora)
    registrar_saida(db, cliente.telefone, texto, agora)
    return "enviado"


def rodar_lembretes(db: Session, agora: datetime) -> ResultadoLembretes:
    """Uma rodada da rotina: tenta cada recorrencia vencida e conta o resultado."""
    contagem = {"enviado": 0, "pulado": 0, "falha": 0}
    for rec in listar_vencidas(db, agora):
        contagem[enviar_lembrete(db, rec, agora)] += 1
    print(f"[lembretes] enviados={contagem['enviado']} pulados={contagem['pulado']} falhas={contagem['falha']}")
    return ResultadoLembretes(enviados=contagem["enviado"], pulados=contagem["pulado"], falhas=contagem["falha"])
