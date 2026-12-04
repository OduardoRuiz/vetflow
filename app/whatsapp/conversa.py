"""
Decide o que responder a cada mensagem, usando o estado da tabela conversas.

Etapas (tudo controlado pelo CODIGO, nao pela IA):
- sem cadastro: "inicio" -> pede o nome -> "cadastro_nome" -> (nome suspeito:
  "cadastro_confirmar_nome", pede um sim) -> pede o consentimento LGPD ->
  "cadastro_consentimento" -> sim cria o cliente;
- "confirmar": ha uma acao pendente; so "sim" ou "nao" (regra em Python);
- "livre": a mensagem vai para a IA (ia/agente.py).
Em qualquer etapa (cliente cadastrado), "parar" e "voltar" ligam/desligam os
lembretes automaticos, tambem pelo codigo.
- "humano" (transbordo): o tutor pediu um atendente ("atendente" ou a opcao 11 do
  menu); o bot fica calado (resposta None) ate o painel devolver a conversa ou
  ate vencer o prazo de servicos/conversas.HORAS_ATENDIMENTO_HUMANO.
"""

import re
import unicodedata
from datetime import datetime
from typing import Callable

from sqlalchemy.orm import Session

from app.erros import TelefoneJaCadastrado
from app.ia import agente
from app.ia.ferramentas import PEDIDO_SIM_NAO, PERGUNTA_APOS_PET, Contexto, executar_acao
from app.ia.ferramentas_loja import ENDERECO_SALVO
from app.schemas import ClienteAtualizacao, ClienteEntrada
from app.servicos.clientes import atualizar_cliente, buscar_cliente_por_telefone, criar_cliente
from app.servicos.configuracoes import obter_configuracao
from app.servicos.conversas import (
    em_atendimento_humano,
    iniciar_atendimento_humano,
    ler_dados,
    obter_ou_criar_conversa,
    salvar_conversa,
)
from app.servicos.mensagens import ultimas_mensagens
from app.whatsapp.payload import MensagemRecebida

RESPOSTA_MIDIA = "Por enquanto só entendo mensagens de texto 🙂"
RESPOSTA_INATIVO = "Seu cadastro está inativo. Por favor, fale com a clínica para reativar 🙂"
NOME_PADRAO_ESTABELECIMENTO = "VetFlow"

# Resposta ao "nao" de cada confirmacao: nada e gravado e o bot pergunta o que
# corrigir (o tutor responde e a IA monta um novo resumo para confirmar).
RESPOSTAS_NAO = {
    "agendar": "Sem problema, não agendei. O que quer mudar: serviço, pet, dia ou horário?",
    "cancelar_agendamento": ("Tudo bem, não cancelei: o agendamento continua marcado. "
                             "Se era outro, me diga o dia e o horário."),
    "cadastrar_pet": "Sem problema, não cadastrei. Me mande os dados do pet de novo, já corrigidos.",
    "pedir_produto": "Sem problema, não fiz o pedido. O que quer mudar: produto, quantidade ou entrega/retirada?",
    "criar_recompra": ("Sem problema, não criei a recompra. O que quer mudar: produto, quantidade, "
                       "intervalo ou entrega/retirada?"),
    "cancelar_recompra": "Tudo bem, não cancelei a recompra. Se era outra, me diga o produto.",
    "cadastrar_endereco": ("Sem problema, não salvei. Me mande o endereço de novo, já corrigido:\n"
                           "CEP, número e complemento (se tiver)."),
    "pedido_recorrencia": "Tudo bem, não fiz o pedido desta vez. Te lembro de novo na próxima data 🐾",
}
AVISO_RETOMAR = (
    "[aviso do sistema] O endereço de entrega foi salvo. Se antes disso o tutor estava fazendo um pedido "
    "ou uma recompra com entrega, continue AGORA chamando pedir_produto ou criar_recompra com o que ele já "
    "pediu (pergunte só o que faltar). Se não estava, pergunte em uma frase curta se pode ajudar em algo mais."
)
AVISO_RETOMAR_PET = (
    "[aviso do sistema] O pet foi cadastrado. Se antes disso o tutor estava marcando um agendamento, "
    "continue AGORA com o que ele já pediu (serviço, dia, horário), usando o nome do pet recém-cadastrado: "
    "chame ver_horarios_livres ou agendar (pergunte só o que faltar). Se não estava, pergunte em uma frase "
    "curta se ele quer agendar algum serviço."
)
# Palavras que o tutor manda por reflexo e que nunca devem virar o NOME (bug real: "Oi" virou "Prazer, Oi!").
# Ja sem acento e sem letras repetidas; o nome so e barrado se TODAS as palavras estiverem aqui.
PALAVRAS_QUE_NAO_SAO_NOME = {
    "oi", "ola", "opa", "eai", "eae", "ei", "helo", "hi", "salve", "bom", "boa", "dia", "tarde", "noite",
    "tudo", "bem", "beleza", "blz", "sim", "nao", "ok", "okay", "menu", "ajuda", "obrigado", "obrigada",
    "valeu", "vlw", "quero", "agendar",
}
RESPOSTA_NAO_PADRAO ="Tudo bem, não fiz nada. Posso ajudar em algo mais?"
RESPOSTA_ATENDENTE = (
    "Certo! Vou chamar alguém da nossa equipe 🙋 Um atendente vai continuar esta conversa por aqui, "
    "no horário de funcionamento da clínica. Até lá, eu fico quietinho 🐾"
)
# Transbordo: palavras que, numa mensagem curta, pedem uma pessoa ("atendente", "falar com um humano")
PALAVRAS_ATENDENTE = {"atendente", "humano", "humana"}
MAX_PALAVRAS_PEDIDO_ATENDENTE = 6


def normalizar_resposta(texto: str) -> list[str]:
    """Minusculas, sem acento, so as palavras: 'Não!' -> ['nao']"""
    sem_acento = unicodedata.normalize("NFKD", texto.lower()).encode("ascii", "ignore").decode("ascii")
    return re.findall(r"[a-z]+", sem_acento)


def classificar_sim_nao(texto: str | None) -> str | None:
    """'sim', 'nao' ou None (qualquer outra coisa). Pedimos ao tutor so sim ou nao."""
    palavras = normalizar_resposta(texto or "")
    if palavras in (["sim"], ["s"]):
        return "sim"
    if palavras in (["nao"], ["n"]):
        return "nao"
    return None


def pediu_atendente(texto: str | None, ultima_resposta_do_bot: str | None) -> bool:
    """
    Transbordo pelo CODIGO, sem IA: mensagem curta com "atendente"/"humano", ou o
    numero da opcao "Falar com um atendente" logo depois do menu (sem o menu antes,
    "11" pode ser uma quantidade).
    """
    if ultima_resposta_do_bot and agente.INICIO_MENU in ultima_resposta_do_bot:
        texto = agente.opcao_do_menu(texto or "") or texto
    palavras = normalizar_resposta(texto or "")
    return (len(palavras) <= MAX_PALAVRAS_PEDIDO_ATENDENTE
            and any(p in PALAVRAS_ATENDENTE for p in palavras))


def _ultima_resposta_do_bot(db: Session, telefone: str) -> str | None:
    """Texto da ultima mensagem que o bot enviou a esse telefone (ou None)."""
    saidas = [t for d, t in ultimas_mensagens(db, telefone, 3) if d == "saida"]
    return saidas[-1] if saidas else None


def _so_saudacao(nome: str) -> bool:
    """'Oi', 'Bom dia', 'oiii', 'tudo bem', 'sim'...: so palavras de conversa, nenhuma de nome."""
    palavras = [re.sub(r"(.)\1+", r"\1", p) for p in normalizar_resposta(nome)]  # 'oiii' -> 'oi'
    return bool(palavras) and all(p in PALAVRAS_QUE_NAO_SAO_NOME for p in palavras)


def validar_nome(texto: str | None) -> str | None:
    """Nome com 2 a 60 caracteres e pelo menos 2 letras (e nao so uma saudacao); espacos extras removidos."""
    nome = " ".join((texto or "").split())
    letras = sum(c.isalpha() for c in nome)
    if 2 <= len(nome) <= 60 and letras >= 2 and not _so_saudacao(nome):
        return nome
    return None


def nome_suspeito(nome: str) -> bool:
    """
    Nome que o bot confirma antes de aceitar ("Pao de batata", "Maria da Silva", "Ana 123"): 3 ou mais
    palavras, ou algo alem de letras, espaco, hifen, apostrofo e ponto. Sem IA: so olha o texto.
    """
    if len(nome.split()) >= 3:
        return True
    return re.fullmatch(r"[^\W\d_]+(?:[ '\-.][^\W\d_]+)*\.?", nome) is None


def _texto_consentimento(db: Session, conversa, nome: str, agora: datetime) -> str:
    """Guarda o nome (etapa do consentimento LGPD) e devolve o texto que pede o 'sim'."""
    salvar_conversa(db, conversa, "cadastro_consentimento", {"nome": nome}, agora)
    nome_estabelecimento = obter_configuracao(db, "nome_estabelecimento", NOME_PADRAO_ESTABELECIMENTO)
    return (
        f"Prazer, {nome.split()[0]}! Para te atender, a {nome_estabelecimento} guarda seu nome, "
        "seu telefone e os dados dos seus pets, só para agendamentos e avisos.\n\n"
        f"Você autoriza? {PEDIDO_SIM_NAO}"
    )


def _receber_nome(db: Session, conversa, texto: str | None, agora: datetime) -> str:
    """Nome valido e comum segue para o consentimento; nome suspeito pede um 'sim' antes."""
    nome = validar_nome(texto)
    if nome is None:
        return "Não entendi seu nome 😅 Pode me dizer como você se chama?"
    if nome_suspeito(nome):
        salvar_conversa(db, conversa, "cadastro_confirmar_nome", {"nome": nome}, agora)
        return f"Posso te chamar de *{nome}*? {PEDIDO_SIM_NAO}"
    return _texto_consentimento(db, conversa, nome, agora)


def _fluxo_cadastro(db: Session, conversa, mensagem: MensagemRecebida, agora: datetime) -> str:
    """Pede nome e consentimento LGPD; com o 'sim', cria o cliente pelo servico do painel."""
    nome_estabelecimento = obter_configuracao(db, "nome_estabelecimento", NOME_PADRAO_ESTABELECIMENTO)
    dados = ler_dados(conversa)

    if conversa.etapa == "cadastro_nome":
        return _receber_nome(db, conversa, mensagem.texto, agora)

    if conversa.etapa == "cadastro_confirmar_nome":
        resposta = classificar_sim_nao(mensagem.texto)
        if resposta == "sim":
            return _texto_consentimento(db, conversa, dados["nome"], agora)
        salvar_conversa(db, conversa, "cadastro_nome", {}, agora)  # "nao" ou outra coisa: nada fica guardado
        if resposta == "nao":
            return "Tudo bem! Então como você se chama?"
        return _receber_nome(db, conversa, mensagem.texto, agora)  # o tutor ja mandou outro nome

    if conversa.etapa == "cadastro_consentimento":
        resposta = classificar_sim_nao(mensagem.texto)
        if resposta is None:
            return PEDIDO_SIM_NAO
        if resposta == "nao":
            salvar_conversa(db, conversa, "inicio", {}, agora)
            return ("Tudo bem. Sem a autorização não consigo fazer agendamentos. "
                    "Se mudar de ideia, é só mandar uma mensagem 🙂")
        try:
            cliente = criar_cliente(
                db, ClienteEntrada(nome=dados["nome"], telefone=mensagem.telefone, consentimento=True), agora
            )
        except TelefoneJaCadastrado:
            # Outra mensagem do mesmo telefone cadastrou primeiro
            cliente = buscar_cliente_por_telefone(db, mensagem.telefone)
        salvar_conversa(db, conversa, "livre", {}, agora, cliente_id=cliente.id)
        return f"Prontinho, {cliente.nome.split()[0]}! 🐾\n\n{agente.MENU}"

    # etapa "inicio" (ou qualquer outra sem cliente): comeca o cadastro
    salvar_conversa(db, conversa, "cadastro_nome", {}, agora)
    return f"Olá! 👋 Eu sou o atendente virtual da {nome_estabelecimento}. Como você se chama?"


def _fluxo_confirmacao(db: Session, conversa, ctx: Contexto, texto: str | None) -> str:
    """Executa ou descarta a acao pendente conforme o 'sim'/'nao' do tutor."""
    resposta = classificar_sim_nao(texto)
    if resposta is None:
        return PEDIDO_SIM_NAO
    pendente = ler_dados(conversa).get("pendente") or {}
    salvar_conversa(db, conversa, "livre", {}, ctx.agora)  # limpa ANTES: nunca executa duas vezes
    if resposta == "nao":
        return RESPOSTAS_NAO.get(pendente.get("acao"), RESPOSTA_NAO_PADRAO)
    return executar_acao(pendente, ctx)


def _comando_lembretes(db: Session, conversa, cliente, texto: str | None, agora: datetime) -> str | None:
    """
    Opt-out pelo CODIGO, sem IA: "parar" grava aceita_lembretes = 0 (nenhuma
    mensagem automatica sai mais) e descarta um lembrete de recompra pendente;
    "voltar" religa. Qualquer outro texto -> None (segue o fluxo normal).
    """
    palavras = normalizar_resposta(texto or "")
    if palavras == ["parar"]:
        atualizar_cliente(db, cliente.id, ClienteAtualizacao(aceita_lembretes=False))
        pendente = ler_dados(conversa).get("pendente") or {}
        if conversa.etapa == "confirmar" and pendente.get("acao") == "pedido_recorrencia":
            salvar_conversa(db, conversa, "livre", {}, agora, cliente_id=cliente.id)
        return ("Pronto, não vou mais enviar lembretes automáticos. 🔕 "
                "Você continua podendo falar comigo quando quiser. Para voltar a receber, responda *voltar*.")
    if palavras == ["voltar"] and cliente.aceita_lembretes == 0:
        atualizar_cliente(db, cliente.id, ClienteAtualizacao(aceita_lembretes=True))
        return "Lembretes religados! 🔔 Vou te avisar quando for hora de repor."
    return None


def responder_mensagem(
    db: Session,
    mensagem: MensagemRecebida,
    agora: datetime,
    conversar: Callable | None = None,
) -> str | None:
    """
    Texto a enviar ao tutor (None = nao responder: a conversa esta com um atendente).
    O cliente vem SEMPRE do telefone do webhook.
    """
    conversa = obter_ou_criar_conversa(db, mensagem.telefone, agora)
    cliente = buscar_cliente_por_telefone(db, mensagem.telefone)

    if cliente is None:
        if mensagem.tipo != "texto" and conversa.etapa != "inicio":
            return RESPOSTA_MIDIA
        return _fluxo_cadastro(db, conversa, mensagem, agora)
    if cliente.ativo != 1:
        return RESPOSTA_INATIVO
    if mensagem.tipo != "texto":
        return RESPOSTA_MIDIA

    comando = _comando_lembretes(db, conversa, cliente, mensagem.texto, agora)
    if comando is not None:
        return comando

    if em_atendimento_humano(conversa, agora):
        return None  # a equipe esta respondendo pelo WhatsApp da clinica (prazo vencido: o bot volta)
    if pediu_atendente(mensagem.texto, _ultima_resposta_do_bot(db, mensagem.telefone)):
        iniciar_atendimento_humano(db, conversa, agora, cliente.id)
        return RESPOSTA_ATENDENTE

    ctx = Contexto(db=db, cliente_id=cliente.id, agora=agora)
    if conversa.etapa == "confirmar":
        era_pet = (ler_dados(conversa).get("pendente") or {}).get("acao") == "cadastrar_pet"  # ler ANTES de limpar
        texto = _fluxo_confirmacao(db, conversa, ctx, mensagem.texto)
        if texto == ENDERECO_SALVO:  # so o "sim" de um endereco produz este texto
            return _retomar_depois_do_endereco(db, conversa, ctx, cliente, mensagem, conversar)
        if era_pet and texto.endswith(PERGUNTA_APOS_PET):  # so o "sim" de um pet produz este final
            return _retomar_depois_do_pet(db, conversa, ctx, cliente, mensagem, conversar, texto)
        return texto

    resultado = agente.responder(
        ctx,
        primeiro_nome=cliente.nome.split()[0],
        nome_estabelecimento=obter_configuracao(db, "nome_estabelecimento", NOME_PADRAO_ESTABELECIMENTO),
        historico=ultimas_mensagens(db, mensagem.telefone, agente.LIMITE_HISTORICO),
        conversar=conversar,
    )
    return _aplicar_resultado(db, conversa, cliente, resultado, agora)


def _retomar_depois_do_endereco(db: Session, conversa, ctx: Contexto, cliente, mensagem: MensagemRecebida,
                                conversar: Callable | None) -> str:
    """
    Endereco salvo no meio de um pedido: a IA ja continua o pedido (novo resumo
    para o "sim") na MESMA resposta, sem o tutor ter que pedir de novo. Se nao
    havia pedido (ou a IA falhar), fica so o "Endereco salvo!".
    """
    return _retomar_com_ia(db, conversa, ctx, cliente, mensagem, conversar,
                           salvo=ENDERECO_SALVO, aviso=AVISO_RETOMAR, se_falhar=ENDERECO_SALVO)


def _retomar_depois_do_pet(db: Session, conversa, ctx: Contexto, cliente, mensagem: MensagemRecebida,
                           conversar: Callable | None, texto_pet: str) -> str:
    """
    Pet cadastrado no meio de um agendamento: a IA ja continua o agendamento na
    MESMA resposta. Sem agendamento em andamento (ou IA fora do ar), o tutor
    recebe o texto de sempre ("Luna cadastrado(a)! Quer agendar algum servico?").
    """
    salvo = texto_pet.removesuffix(f" {PERGUNTA_APOS_PET}")
    return _retomar_com_ia(db, conversa, ctx, cliente, mensagem, conversar,
                           salvo=salvo, aviso=AVISO_RETOMAR_PET, se_falhar=texto_pet)


def _retomar_com_ia(db: Session, conversa, ctx: Contexto, cliente, mensagem: MensagemRecebida,
                    conversar: Callable | None, salvo: str, aviso: str, se_falhar: str) -> str:
    """Chama a IA de novo com o aviso do sistema; `salvo` vai na frente da resposta dela."""
    resultado = agente.responder(
        ctx,
        primeiro_nome=cliente.nome.split()[0],
        nome_estabelecimento=obter_configuracao(db, "nome_estabelecimento", NOME_PADRAO_ESTABELECIMENTO),
        historico=ultimas_mensagens(db, mensagem.telefone, agente.LIMITE_HISTORICO),
        conversar=conversar,
        extras=[{"role": "assistant", "content": salvo}, {"role": "user", "content": aviso}],
    )
    if resultado.texto in (agente.MENU, agente.RESPOSTA_FALHA_LLM):
        return se_falhar
    return f"{salvo}\n\n{_aplicar_resultado(db, conversa, cliente, resultado, ctx.agora)}"


def _aplicar_resultado(db: Session, conversa, cliente, resultado: agente.ResultadoAgente, agora: datetime) -> str:
    """Guarda a acao pendente (se houver) e devolve o texto para o tutor."""
    if resultado.pendente is not None:
        salvar_conversa(db, conversa, "confirmar", {"pendente": resultado.pendente}, agora, cliente_id=cliente.id)
    elif conversa.cliente_id != cliente.id or conversa.etapa != "livre":
        salvar_conversa(db, conversa, "livre", {}, agora, cliente_id=cliente.id)
    return resultado.texto
