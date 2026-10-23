"""
Modelos do banco de dados do VetFlow
Estes modelos refletem exatamente o schema.sql e sao usados para consultar e gravar dados.
"""

from sqlalchemy import Column, Integer, String, Text, ForeignKey, CheckConstraint, Index
from sqlalchemy import Boolean, DateTime, UniqueConstraint, ForeignKeyConstraint, func
from sqlalchemy.orm import relationship
from app.db import Base


class Configuracoes(Base):
    """Tabela de configuracoes do sistema (chave/valor)"""
    __tablename__ = "configuracoes"
    
    chave = Column(String, primary_key=True)
    valor = Column(String, nullable=False)
    descricao = Column(String)


class Usuarios(Base):
    """Usuarios do painel (funcionarios com login)"""
    __tablename__ = "usuarios"
    
    id = Column(Integer, primary_key=True)
    nome = Column(String, nullable=False)
    email = Column(String, nullable=False, unique=True)
    senha_hash = Column(String, nullable=False)
    papel = Column(String, nullable=False)  # 'admin', 'atendente', 'veterinario'
    ativo = Column(Integer, nullable=False, default=1)
    criado_em = Column(String, nullable=False, default=func.datetime('now', 'localtime'))
    
    __table_args__ = (
        CheckConstraint("papel IN ('admin', 'atendente', 'veterinario')", name="ck_usuarios_papel"),
        CheckConstraint("ativo IN (0, 1)", name="ck_usuarios_ativo"),
    )


class Clientes(Base):
    """Clientes (tutores) - identificados pelo telefone do WhatsApp"""
    __tablename__ = "clientes"
    
    id = Column(Integer, primary_key=True)
    nome = Column(String, nullable=False)
    telefone = Column(String, nullable=False, unique=True)
    cpf = Column(String)
    email = Column(String)
    aceita_lembretes = Column(Integer, nullable=False, default=1)
    consentimento_lgpd_em = Column(String)
    ativo = Column(Integer, nullable=False, default=1)
    criado_em = Column(String, nullable=False, default=func.datetime('now', 'localtime'))
    
    __table_args__ = (
        CheckConstraint("aceita_lembretes IN (0, 1)", name="ck_clientes_aceita_lembretes"),
        CheckConstraint("ativo IN (0, 1)", name="ck_clientes_ativo"),
    )
    
    enderecos = relationship("Enderecos", back_populates="cliente", cascade="all, delete-orphan")
    pets = relationship("Pets", back_populates="cliente", cascade="all, delete-orphan")


class Enderecos(Base):
    """Enderecos dos clientes"""
    __tablename__ = "enderecos"
    
    id = Column(Integer, primary_key=True)
    cliente_id = Column(Integer, ForeignKey("clientes.id", ondelete="CASCADE"), nullable=False)
    apelido = Column(String)
    cep = Column(String)
    rua = Column(String, nullable=False)
    numero = Column(String, nullable=False)
    complemento = Column(String)
    bairro = Column(String)
    cidade = Column(String, nullable=False)
    uf = Column(String, nullable=False)
    referencia = Column(String)
    padrao = Column(Integer, nullable=False, default=0)
    
    __table_args__ = (
        CheckConstraint("length(uf) = 2", name="ck_enderecos_uf"),
        CheckConstraint("padrao IN (0, 1)", name="ck_enderecos_padrao"),
        Index("ix_enderecos_cliente", "cliente_id"),
    )
    
    cliente = relationship("Clientes", back_populates="enderecos")


class Pets(Base):
    """Pets dos clientes"""
    __tablename__ = "pets"
    
    id = Column(Integer, primary_key=True)
    cliente_id = Column(Integer, ForeignKey("clientes.id", ondelete="CASCADE"), nullable=False)
    nome = Column(String, nullable=False)
    especie = Column(String, nullable=False)  # 'cao', 'gato', 'outro'
    raca = Column(String)
    porte = Column(String)  # 'pequeno', 'medio', 'grande'
    data_nascimento = Column(String)
    observacoes = Column(String)
    ativo = Column(Integer, nullable=False, default=1)
    
    __table_args__ = (
        CheckConstraint("especie IN ('cao', 'gato', 'outro')", name="ck_pets_especie"),
        CheckConstraint("porte IN ('pequeno', 'medio', 'grande')", name="ck_pets_porte"),
        CheckConstraint("ativo IN (0, 1)", name="ck_pets_ativo"),
        UniqueConstraint("id", "cliente_id", name="uq_pets_cliente"),
    )
    
    cliente = relationship("Clientes", back_populates="pets")


class Profissionais(Base):
    """Profissionais (veterinarios, esteticistas)"""
    __tablename__ = "profissionais"
    
    id = Column(Integer, primary_key=True)
    nome = Column(String, nullable=False)
    tipo = Column(String, nullable=False)  # 'veterinario', 'esteticista'
    usuario_id = Column(Integer, ForeignKey("usuarios.id", ondelete="SET NULL"), unique=True)
    ativo = Column(Integer, nullable=False, default=1)
    
    __table_args__ = (
        CheckConstraint("tipo IN ('veterinario', 'esteticista')", name="ck_profissionais_tipo"),
        CheckConstraint("ativo IN (0, 1)", name="ck_profissionais_ativo"),
    )
    
    usuario = relationship("Usuarios")
    servicos = relationship("ProfissionalServicos", back_populates="profissional")
    expedientes = relationship("Expediente", back_populates="profissional", cascade="all, delete-orphan")
    bloqueios = relationship("Bloqueios", back_populates="profissional", cascade="all, delete-orphan")


class Servicos(Base):
    """Servicos oferecidos pela clinica/pet shop"""
    __tablename__ = "servicos"
    
    id = Column(Integer, primary_key=True)
    nome = Column(String, nullable=False)
    categoria = Column(String, nullable=False)  # 'consulta', 'estetica'
    duracao_min = Column(Integer, nullable=False)
    preco_centavos = Column(Integer, nullable=False, default=0)
    ativo = Column(Integer, nullable=False, default=1)
    
    __table_args__ = (
        CheckConstraint("categoria IN ('consulta', 'estetica')", name="ck_servicos_categoria"),
        CheckConstraint("duracao_min > 0", name="ck_servicos_duracao"),
        CheckConstraint("preco_centavos >= 0", name="ck_servicos_preco"),
        CheckConstraint("ativo IN (0, 1)", name="ck_servicos_ativo"),
    )
    
    profissionais = relationship("ProfissionalServicos", back_populates="servico")


class ProfissionalServicos(Base):
    """Relacionamento muitos-para-muitos entre profissionais e servicos"""
    __tablename__ = "profissional_servicos"
    
    profissional_id = Column(Integer, ForeignKey("profissionais.id", ondelete="CASCADE"), nullable=False, primary_key=True)
    servico_id = Column(Integer, ForeignKey("servicos.id", ondelete="CASCADE"), nullable=False, primary_key=True)
    
    profissional = relationship("Profissionais", back_populates="servicos")
    servico = relationship("Servicos", back_populates="profissionais")


class Expediente(Base):
    """Expediente semanal dos profissionais"""
    __tablename__ = "expediente"
    
    id = Column(Integer, primary_key=True)
    profissional_id = Column(Integer, ForeignKey("profissionais.id", ondelete="CASCADE"), nullable=False)
    dia_semana = Column(Integer, nullable=False)  # 0=segunda ... 6=domingo
    hora_inicio = Column(String, nullable=False)  # 'HH:MM'
    hora_fim = Column(String, nullable=False)  # 'HH:MM'
    
    __table_args__ = (
        CheckConstraint("dia_semana BETWEEN 0 AND 6", name="ck_expediente_dia"),
        CheckConstraint("hora_fim > hora_inicio", name="ck_expediente_horas"),
        Index("ix_expediente_prof_dia", "profissional_id", "dia_semana"),
    )
    
    profissional = relationship("Profissionais", back_populates="expedientes")


class Bloqueios(Base):
    """Bloqueios de horario (folgas, ferias, feriados)"""
    __tablename__ = "bloqueios"
    
    id = Column(Integer, primary_key=True)
    profissional_id = Column(Integer, ForeignKey("profissionais.id", ondelete="CASCADE"))
    data_hora_inicio = Column(String, nullable=False)  # 'YYYY-MM-DD HH:MM'
    data_hora_fim = Column(String, nullable=False)  # 'YYYY-MM-DD HH:MM'
    motivo = Column(String)
    
    __table_args__ = (
        CheckConstraint("data_hora_fim > data_hora_inicio", name="ck_bloqueios_periodo"),
        Index("ix_bloqueios_periodo", "data_hora_inicio", "data_hora_fim"),
    )
    
    profissional = relationship("Profissionais", back_populates="bloqueios")


class Agendamentos(Base):
    """Agendamentos de servicos"""
    __tablename__ = "agendamentos"
    
    id = Column(Integer, primary_key=True)
    cliente_id = Column(Integer, ForeignKey("clientes.id"), nullable=False)
    pet_id = Column(Integer, nullable=False)
    servico_id = Column(Integer, ForeignKey("servicos.id"), nullable=False)
    profissional_id = Column(Integer, nullable=False)
    data_hora_inicio = Column(String, nullable=False)  # 'YYYY-MM-DD HH:MM'
    data_hora_fim = Column(String, nullable=False)  # 'YYYY-MM-DD HH:MM'
    status = Column(String, nullable=False, default="agendado")
    origem = Column(String, nullable=False, default="whatsapp")
    observacoes = Column(String)
    criado_em = Column(String, nullable=False, default=func.datetime('now', 'localtime'))
    
    __table_args__ = (
        CheckConstraint("status IN ('agendado', 'confirmado', 'concluido', 'cancelado', 'faltou')", name="ck_agendamentos_status"),
        CheckConstraint("origem IN ('whatsapp', 'painel')", name="ck_agendamentos_origem"),
        CheckConstraint("data_hora_fim > data_hora_inicio", name="ck_agendamentos_horas"),
        Index("ix_agend_inicio", "data_hora_inicio"),
        Index("ix_agend_cliente", "cliente_id"),
        Index("ix_agend_status", "status"),
        ForeignKeyConstraint(
            ["pet_id", "cliente_id"],
            ["pets.id", "pets.cliente_id"],
            name="fk_agendamentos_pet_cliente"
        ),
        ForeignKeyConstraint(
            ["profissional_id", "servico_id"],
            ["profissional_servicos.profissional_id", "profissional_servicos.servico_id"],
            name="fk_agendamentos_prof_servico"
        ),
    )
    
    cliente = relationship("Clientes")
    servico = relationship("Servicos")
    slots = relationship("AgendaSlots", back_populates="agendamento", cascade="all, delete-orphan")


class AgendaSlots(Base):
    """Slots ocupados na agenda (trava anti-duplo agendamento)"""
    __tablename__ = "agenda_slots"
    
    agendamento_id = Column(Integer, ForeignKey("agendamentos.id", ondelete="CASCADE"), nullable=False, primary_key=True)
    profissional_id = Column(Integer, ForeignKey("profissionais.id"), nullable=False, primary_key=True)
    slot_inicio = Column(String, nullable=False, primary_key=True)
    
    __table_args__ = (
        UniqueConstraint("profissional_id", "slot_inicio", name="uq_agenda_slots_prof_slot"),
    )
    
    agendamento = relationship("Agendamentos", back_populates="slots")


class Produtos(Base):
    """Produtos vendidos pela clinica/pet shop"""
    __tablename__ = "produtos"
    
    id = Column(Integer, primary_key=True)
    nome = Column(String, nullable=False)
    categoria = Column(String, nullable=False)  # 'racao', 'areia', 'higiene', 'outro'
    unidade = Column(String)
    preco_centavos = Column(Integer, nullable=False, default=0)
    estoque = Column(Integer, nullable=False, default=0)
    ativo = Column(Integer, nullable=False, default=1)
    
    __table_args__ = (
        CheckConstraint("categoria IN ('racao', 'areia', 'higiene', 'outro')", name="ck_produtos_categoria"),
        CheckConstraint("preco_centavos >= 0", name="ck_produtos_preco"),
        CheckConstraint("estoque >= 0", name="ck_produtos_estoque"),
        CheckConstraint("ativo IN (0, 1)", name="ck_produtos_ativo"),
    )


class Recorrencias(Base):
    """Compras recorrentes de produtos"""
    __tablename__ = "recorrencias"
    
    id = Column(Integer, primary_key=True)
    cliente_id = Column(Integer, ForeignKey("clientes.id", ondelete="CASCADE"), nullable=False)
    pet_id = Column(Integer, ForeignKey("pets.id", ondelete="SET NULL"))
    produto_id = Column(Integer, ForeignKey("produtos.id"), nullable=False)
    quantidade = Column(Integer, nullable=False, default=1)
    intervalo_dias = Column(Integer, nullable=False)
    proxima_data = Column(String, nullable=False)  # 'YYYY-MM-DD'
    entrega_tipo = Column(String, nullable=False)  # 'entrega', 'retirada'
    endereco_id = Column(Integer, ForeignKey("enderecos.id", ondelete="SET NULL"))
    ativa = Column(Integer, nullable=False, default=1)
    criado_em = Column(String, nullable=False, default=func.datetime('now', 'localtime'))
    
    __table_args__ = (
        CheckConstraint("quantidade > 0", name="ck_recorrencias_quantidade"),
        CheckConstraint("intervalo_dias > 0", name="ck_recorrencias_intervalo"),
        CheckConstraint("entrega_tipo IN ('entrega', 'retirada')", name="ck_recorrencias_entrega"),
        CheckConstraint("ativa IN (0, 1)", name="ck_recorrencias_ativa"),
        CheckConstraint("entrega_tipo = 'retirada' OR endereco_id IS NOT NULL", name="ck_recorrencias_endereco"),
        Index("ix_recorrencias_vencimento", "proxima_data"),
    )
    
    cliente = relationship("Clientes")
    pet = relationship("Pets")
    produto = relationship("Produtos")
    endereco = relationship("Enderecos")


class Pedidos(Base):
    """Pedidos de produtos"""
    __tablename__ = "pedidos"
    
    id = Column(Integer, primary_key=True)
    cliente_id = Column(Integer, ForeignKey("clientes.id"), nullable=False)
    recorrencia_id = Column(Integer, ForeignKey("recorrencias.id", ondelete="SET NULL"))
    entrega_tipo = Column(String, nullable=False)  # 'entrega', 'retirada'
    endereco_id = Column(Integer, ForeignKey("enderecos.id", ondelete="SET NULL"))
    status = Column(String, nullable=False, default="pendente")
    origem = Column(String, nullable=False, default="whatsapp")
    total_centavos = Column(Integer, nullable=False, default=0)
    observacoes = Column(String)
    criado_em = Column(String, nullable=False, default=func.datetime('now', 'localtime'))
    atualizado_em = Column(String, nullable=False, default=func.datetime('now', 'localtime'))
    
    __table_args__ = (
        CheckConstraint("entrega_tipo IN ('entrega', 'retirada')", name="ck_pedidos_entrega"),
        CheckConstraint("status IN ('pendente', 'confirmado', 'separando', 'pronto', 'entregue', 'cancelado')", name="ck_pedidos_status"),
        CheckConstraint("origem IN ('whatsapp', 'painel', 'recorrencia')", name="ck_pedidos_origem"),
        CheckConstraint("total_centavos >= 0", name="ck_pedidos_total"),
        CheckConstraint("entrega_tipo = 'retirada' OR endereco_id IS NOT NULL", name="ck_pedidos_endereco"),
        Index("ix_pedidos_status", "status"),
        Index("ix_pedidos_cliente", "cliente_id"),
        Index("ix_pedidos_criado", "criado_em"),
    )
    
    cliente = relationship("Clientes")
    recorrencia = relationship("Recorrencias")
    endereco = relationship("Enderecos")
    itens = relationship("ItensPedido", back_populates="pedido", cascade="all, delete-orphan")


class ItensPedido(Base):
    """Itens de um pedido"""
    __tablename__ = "itens_pedido"
    
    id = Column(Integer, primary_key=True)
    pedido_id = Column(Integer, ForeignKey("pedidos.id", ondelete="CASCADE"), nullable=False)
    produto_id = Column(Integer, ForeignKey("produtos.id"), nullable=False)
    quantidade = Column(Integer, nullable=False)
    preco_unit_centavos = Column(Integer, nullable=False)
    
    __table_args__ = (
        CheckConstraint("quantidade > 0", name="ck_itens_quantidade"),
        CheckConstraint("preco_unit_centavos >= 0", name="ck_itens_preco"),
        Index("ix_itens_pedido", "pedido_id"),
    )
    
    pedido = relationship("Pedidos", back_populates="itens")
    produto = relationship("Produtos")


class Conversas(Base):
    """Estado da conversa no WhatsApp"""
    __tablename__ = "conversas"
    
    id = Column(Integer, primary_key=True)
    telefone = Column(String, nullable=False, unique=True)
    cliente_id = Column(Integer, ForeignKey("clientes.id", ondelete="SET NULL"))
    etapa = Column(String, nullable=False, default="inicio")
    dados_json = Column(String, nullable=False, default="{}")
    atualizado_em = Column(String, nullable=False, default=func.datetime('now', 'localtime'))
    
    cliente = relationship("Clientes")


class MensagensLog(Base):
    """Log de mensagens do WhatsApp"""
    __tablename__ = "mensagens_log"
    
    id = Column(Integer, primary_key=True)
    mensagem_externa_id = Column(String, unique=True)
    telefone = Column(String, nullable=False)
    direcao = Column(String, nullable=False)  # 'entrada', 'saida'
    texto = Column(String)
    criado_em = Column(String, nullable=False, default=func.datetime('now', 'localtime'))
    
    __table_args__ = (
        CheckConstraint("direcao IN ('entrada', 'saida')", name="ck_mensagens_direcao"),
        Index("ix_mensagens_tel", "telefone", "criado_em"),
    )


class Avaliacoes(Base):
    """Avaliacoes dos clientes sobre o atendimento"""
    __tablename__ = "avaliacoes"
    
    id = Column(Integer, primary_key=True)
    cliente_id = Column(Integer, ForeignKey("clientes.id", ondelete="CASCADE"), nullable=False)
    agendamento_id = Column(Integer, ForeignKey("agendamentos.id", ondelete="SET NULL"))
    nota = Column(Integer, nullable=False)
    comentario = Column(String)
    criado_em = Column(String, nullable=False, default=func.datetime('now', 'localtime'))
    
    __table_args__ = (
        CheckConstraint("nota BETWEEN 1 AND 5", name="ck_avaliacoes_nota"),
    )
    
    cliente = relationship("Clientes")
    agendamento = relationship("Agendamentos")
