"""
Excecoes de negocio do VetFlow
Estas excecoes sao levantadas quando algo da errado nas regras de negocio.
Todas herdam de ErroDeNegocio, a classe-base das excecoes de negocio.
"""


class ErroDeNegocio(Exception):
    """Classe-base de todas as excecoes de negocio do VetFlow"""
    pass


class HorarioIndisponivel(ErroDeNegocio):
    """Levantada quando o horario solicitado nao esta disponivel"""
    pass


class ClienteNaoEncontrado(ErroDeNegocio):
    """Levantada quando um cliente nao e encontrado no sistema"""
    pass


class ServicoNaoEncontrado(ErroDeNegocio):
    """Levantada quando um servico nao e encontrado no sistema"""
    pass


class ConfirmacaoPendente(ErroDeNegocio):
    """Levantada quando uma acao precisa de confirmacao do usuario"""
    pass


class PetNaoPertenceAoCliente(ErroDeNegocio):
    """Levantada quando o pet informado nao pertence ao cliente"""
    def __init__(self, mensagem: str = "O pet informado nao pertence a este cliente."):
        super().__init__(mensagem)


class AgendamentoNaoEncontrado(ErroDeNegocio):
    """Levantada quando um agendamento nao e encontrado no sistema"""
    def __init__(self, mensagem: str = "Agendamento nao encontrado."):
        super().__init__(mensagem)


class ForaDaJanelaDeAgendamento(ErroDeNegocio):
    """Levantada quando a data pedida esta fora da antecedencia minima ou da janela maxima"""
    def __init__(self, mensagem: str = "A data pedida esta fora da janela de agendamento permitida."):
        super().__init__(mensagem)


class AgendamentoJaCancelado(ErroDeNegocio):
    """Levantada quando se tenta alterar um agendamento que ja esta cancelado"""
    def __init__(self, mensagem: str = "Este agendamento ja esta cancelado."):
        super().__init__(mensagem)


class AgendamentoNaoCancelavel(ErroDeNegocio):
    """Levantada quando o status do agendamento nao permite cancelamento"""
    def __init__(self, mensagem: str = "Este agendamento nao pode ser cancelado."):
        super().__init__(mensagem)


class ConfiguracaoAusente(ErroDeNegocio):
    """Levantada quando uma configuracao obrigatoria nao existe na tabela configuracoes"""
    def __init__(self, mensagem: str = "Configuracao obrigatoria ausente no banco."):
        super().__init__(mensagem)


class CredenciaisInvalidas(ErroDeNegocio):
    """Levantada quando e-mail/senha estao errados ou o token e invalido/expirado"""
    def __init__(self, mensagem: str = "E-mail ou senha invalidos."):
        super().__init__(mensagem)


class EmailJaCadastrado(ErroDeNegocio):
    """Levantada quando se tenta cadastrar um e-mail que ja existe"""
    def __init__(self, mensagem: str = "Este e-mail ja esta cadastrado."):
        super().__init__(mensagem)


class SenhaInvalida(ErroDeNegocio):
    """Levantada quando a senha nao atende a regra minima/maxima"""
    def __init__(self, mensagem: str = "A senha precisa ter entre 8 caracteres e 72 bytes (UTF-8)."):
        super().__init__(mensagem)


class TelefoneInvalido(ErroDeNegocio):
    """Levantada quando o telefone nao tem DDD/DDI valido"""
    def __init__(self, mensagem: str = "Telefone invalido: informe DDD + numero, com ou sem o DDI 55."):
        super().__init__(mensagem)


class TelefoneJaCadastrado(ErroDeNegocio):
    """Levantada quando o telefone ja esta cadastrado em outro cliente"""
    def __init__(self, mensagem: str = "Este telefone ja esta cadastrado."):
        super().__init__(mensagem)


class ConsentimentoObrigatorio(ErroDeNegocio):
    """Levantada quando se cria um cliente sem o consentimento LGPD"""
    def __init__(self, mensagem: str = "E obrigatorio confirmar o consentimento de uso dos dados (LGPD)."):
        super().__init__(mensagem)


class EnderecoNaoEncontrado(ErroDeNegocio):
    """Levantada quando o endereco nao existe (ou nao pertence ao cliente informado)"""
    def __init__(self, mensagem: str = "Endereco nao encontrado."):
        super().__init__(mensagem)


class PetNaoEncontrado(ErroDeNegocio):
    """Levantada quando o pet nao existe (ou nao pertence ao cliente informado)"""
    def __init__(self, mensagem: str = "Pet nao encontrado."):
        super().__init__(mensagem)


class PetJaCadastrado(ErroDeNegocio):
    """Levantada quando o cliente ja tem um pet ativo com esse nome"""
    def __init__(self, nome: str = ""):
        self.nome = nome
        super().__init__(f"Ja existe um pet chamado {nome} para este tutor." if nome
                         else "Ja existe um pet com esse nome para este tutor.")


class ProfissionalNaoEncontrado(ErroDeNegocio):
    """Levantada quando o profissional nao existe (ou esta inativo, quando a regra exige ativo)"""
    def __init__(self, mensagem: str = "Profissional nao encontrado."):
        super().__init__(mensagem)


class ExpedienteNaoEncontrado(ErroDeNegocio):
    """Levantada quando o trecho de expediente nao existe"""
    def __init__(self, mensagem: str = "Expediente nao encontrado."):
        super().__init__(mensagem)


class BloqueioNaoEncontrado(ErroDeNegocio):
    """Levantada quando o bloqueio nao existe"""
    def __init__(self, mensagem: str = "Bloqueio nao encontrado."):
        super().__init__(mensagem)


class ExpedienteInvalido(ErroDeNegocio):
    """Levantada quando o trecho de expediente e invalido (horario, alinhamento ao slot)"""
    def __init__(self, mensagem: str = "Expediente invalido."):
        super().__init__(mensagem)


class BloqueioInvalido(ErroDeNegocio):
    """Levantada quando o bloqueio e invalido (periodo invertido)"""
    def __init__(self, mensagem: str = "Bloqueio invalido: o fim deve ser maior que o inicio."):
        super().__init__(mensagem)


class ExpedienteSobreposto(ErroDeNegocio):
    """Levantada quando o novo trecho se sobrepoe a outro do mesmo profissional e dia"""
    def __init__(self, mensagem: str = "Ja existe um trecho de expediente que se sobrepoe a este no mesmo dia."):
        super().__init__(mensagem)


class VinculoJaExiste(ErroDeNegocio):
    """Levantada quando o profissional ja esta vinculado ao servico"""
    def __init__(self, mensagem: str = "Esse profissional ja faz esse servico."):
        super().__init__(mensagem)


class VinculoNaoEncontrado(ErroDeNegocio):
    """Levantada quando o vinculo profissional-servico nao existe"""
    def __init__(self, mensagem: str = "Vinculo nao encontrado."):
        super().__init__(mensagem)


class VinculoEmUso(ErroDeNegocio):
    """Levantada quando se tenta remover um vinculo que tem agendamentos no historico"""
    def __init__(self, mensagem: str = "Este vínculo tem agendamentos no histórico. Desative o serviço ou o profissional em vez de removê-lo."):
        super().__init__(mensagem)


class NomeAmbiguo(ErroDeNegocio):
    """Levantada quando um nome (de servico ou pet) combina com mais de um cadastro"""
    def __init__(self, mensagem: str = "Esse nome combina com mais de um cadastro."):
        super().__init__(mensagem)


class ProdutoNaoEncontrado(ErroDeNegocio):
    """Levantada quando o produto nao existe (ou esta inativo, quando a regra exige ativo)"""
    def __init__(self, mensagem: str = "Produto nao encontrado."):
        super().__init__(mensagem)


class EstoqueInsuficiente(ErroDeNegocio):
    """Levantada quando nao ha estoque para a quantidade pedida"""
    def __init__(self, mensagem: str = "Estoque insuficiente para esse pedido."):
        super().__init__(mensagem)


class PedidoInvalido(ErroDeNegocio):
    """Levantada quando o pedido nao tem itens ou repete o mesmo produto"""
    def __init__(self, mensagem: str = "Pedido invalido."):
        super().__init__(mensagem)


class EnderecoObrigatorio(ErroDeNegocio):
    """Levantada quando a entrega e pedida sem endereco do cliente"""
    def __init__(self, mensagem: str = "Para entrega e preciso um endereco cadastrado."):
        super().__init__(mensagem)


class PedidoNaoEncontrado(ErroDeNegocio):
    """Levantada quando o pedido nao existe (ou nao e do cliente informado)"""
    def __init__(self, mensagem: str = "Pedido nao encontrado."):
        super().__init__(mensagem)


class PedidoJaCancelado(ErroDeNegocio):
    """Levantada quando se tenta cancelar ou mudar um pedido ja cancelado"""
    def __init__(self, mensagem: str = "Este pedido ja esta cancelado."):
        super().__init__(mensagem)


class PedidoNaoCancelavel(ErroDeNegocio):
    """Levantada quando o pedido ja foi entregue e nao pode ser cancelado"""
    def __init__(self, mensagem: str = "Pedido entregue nao pode ser cancelado."):
        super().__init__(mensagem)


class RecorrenciaNaoEncontrada(ErroDeNegocio):
    """Levantada quando a recorrencia nao existe (ou nao e do cliente informado)"""
    def __init__(self, mensagem: str = "Recompra nao encontrada."):
        super().__init__(mensagem)


class TransicaoInvalida(ErroDeNegocio):
    """Levantada quando a mudanca de status do agendamento nao e permitida"""
    def __init__(self, mensagem: str = "Essa transicao de status nao e permitida."):
        super().__init__(mensagem)


class AtendimentoNaoEncontrado(ErroDeNegocio):
    """Levantada quando a conversa nao existe ou nao esta com um atendente (o bot ja responde)"""
    def __init__(self, mensagem: str = "Esta conversa nao esta com a equipe; o bot ja responde."):
        super().__init__(mensagem)


class InformacoesClinicaIndisponiveis(ErroDeNegocio):
    """Levantada quando o arquivo com as informacoes da clinica falta ou esta vazio"""
    def __init__(self, mensagem: str = "As informacoes da clinica nao estao disponiveis agora."):
        super().__init__(mensagem)
