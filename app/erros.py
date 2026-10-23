"""
Excecoes de negocio do VetFlow
Estas excecoes sao levantadas quando algo da errado nas regras de negocio.
"""


class HorarioIndisponivel(Exception):
    """Levantada quando o horario solicitado nao esta disponivel"""
    pass


class ClienteNaoEncontrado(Exception):
    """Levantada quando um cliente nao e encontrado no sistema"""
    pass


class ServicoNaoEncontrado(Exception):
    """Levantada quando um servico nao e encontrado no sistema"""
    pass


class ConfirmacaoPendente(Exception):
    """Levantada quando uma acao precisa de confirmacao do usuario"""
    pass
