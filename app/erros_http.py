"""
Traducao de excecoes de negocio em status HTTP (camada de apresentacao).
ERROS_PARA_STATUS e o unico lugar do mapeamento; status_para percorre o MRO
da excecao, entao uma subclasse herda o status da classe pai mapeada.
Excecao de negocio sem mapeamento cai em 400.
"""

from app.erros import (
    AgendamentoJaCancelado,
    AgendamentoNaoCancelavel,
    AgendamentoNaoEncontrado,
    AtendimentoNaoEncontrado,
    BloqueioInvalido,
    BloqueioNaoEncontrado,
    ClienteNaoEncontrado,
    ConsentimentoObrigatorio,
    EmailJaCadastrado,
    EnderecoNaoEncontrado,
    EnderecoObrigatorio,
    ErroDeNegocio,
    EstoqueInsuficiente,
    NomeAmbiguo,
    PedidoInvalido,
    PedidoJaCancelado,
    PedidoNaoCancelavel,
    PedidoNaoEncontrado,
    ProdutoNaoEncontrado,
    RecorrenciaNaoEncontrada,
    ExpedienteInvalido,
    ExpedienteNaoEncontrado,
    ExpedienteSobreposto,
    ForaDaJanelaDeAgendamento,
    HorarioIndisponivel,
    PetJaCadastrado,
    PetNaoEncontrado,
    PetNaoPertenceAoCliente,
    ProfissionalNaoEncontrado,
    SenhaInvalida,
    ServicoNaoEncontrado,
    TelefoneInvalido,
    TelefoneJaCadastrado,
    TransicaoInvalida,
    VinculoEmUso,
    VinculoJaExiste,
    VinculoNaoEncontrado,
)

ERROS_PARA_STATUS: dict[type[ErroDeNegocio], int] = {
    # clientes / enderecos / pets
    ClienteNaoEncontrado: 404,
    EnderecoNaoEncontrado: 404,
    PetNaoEncontrado: 404,
    PetJaCadastrado: 409,
    TelefoneJaCadastrado: 409,
    TelefoneInvalido: 422,
    ConsentimentoObrigatorio: 422,
    # agenda
    HorarioIndisponivel: 409,
    ForaDaJanelaDeAgendamento: 422,
    AgendamentoNaoEncontrado: 404,
    ServicoNaoEncontrado: 404,
    AgendamentoJaCancelado: 409,
    AgendamentoNaoCancelavel: 409,
    TransicaoInvalida: 409,
    PetNaoPertenceAoCliente: 422,
    # catalogo: servicos, profissionais, expediente e bloqueios
    ProfissionalNaoEncontrado: 404,
    ExpedienteNaoEncontrado: 404,
    BloqueioNaoEncontrado: 404,
    VinculoNaoEncontrado: 404,
    ExpedienteInvalido: 422,
    BloqueioInvalido: 422,
    ExpedienteSobreposto: 409,
    VinculoJaExiste: 409,
    VinculoEmUso: 409,
    # usuarios do painel
    EmailJaCadastrado: 409,
    SenhaInvalida: 422,
    # loja: produtos, pedidos e recorrencias
    ProdutoNaoEncontrado: 404,
    EstoqueInsuficiente: 409,
    PedidoInvalido: 422,
    EnderecoObrigatorio: 422,
    PedidoNaoEncontrado: 404,
    PedidoJaCancelado: 409,
    PedidoNaoCancelavel: 409,
    RecorrenciaNaoEncontrada: 404,
    # atendimento humano (transbordo)
    AtendimentoNaoEncontrado: 404,
    NomeAmbiguo: 422,
}


def status_para(exc: ErroDeNegocio) -> int:
    """Devolve o status HTTP da excecao subindo no MRO; sem mapeamento -> 400"""
    for classe in type(exc).__mro__:
        if classe in ERROS_PARA_STATUS:
            return ERROS_PARA_STATUS[classe]
    return 400
