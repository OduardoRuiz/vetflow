Crie o visual de um site/sistema para o pet shop e clínica veterinária "Happy Paws".
Siga rigorosamente a direção de arte abaixo.

## CONCEITO
Estilo "bold outline illustration" com contraste forte: um personagem ilustrado
em contorno escuro grosso e degradê cinza, sobre um fundo em degradê azul-água
vibrante, com tipografia gigante. A sensação é de saúde, confiança e
cuidado, mas com personalidade, humor e ousadia. Nada de visual hospitalar frio
nem de petshop genérico com patinhas e ossinhos clipart.

## PALETA (usar exatamente estas cores)
- Turquesa: #17B8A8 (cor principal, topo dos degradês, cards)
- Azul-petróleo: #08434F (base dos degradês, áreas escuras)
- Tinta: #0D1B1E (contornos, textos principais, botões escuros; nunca usar preto puro)
- Coral: #FF7A59 (cor de contraste, usada SÓ em ações e destaques: agendar, comprar, WhatsApp)
- Gelo: #EEF6F3 (fundo de página e painéis)
- Branco: #FFFFFF (textos sobre fundo escuro e cards)
Regra: fundos principais usam degradê vertical de #17B8A8 para #08434F.
O coral nunca vira fundo grande; aparece em no máximo 1 ou 2 elementos por tela.

## TIPOGRAFIA
- Títulos: Archivo Black, MAIÚSCULAS, muito grandes (80px+ no hero),
  entrelinha apertada (0.9), letter-spacing levemente negativo.
  Títulos em duas cores sobrepostas (ex.: primeira palavra em Tinta,
  segunda em Branco), podendo sobrepor parcialmente a ilustração.
- Textos: DM Sans, 400 e 500, 14 a 18px, entrelinha 1.5.
- Rótulos pequenos: DM Sans 11 a 12px, MAIÚSCULAS, letter-spacing 1px.
- Contraste contínuo de escala: títulos gigantes ao lado de textos minúsculos.

## ILUSTRAÇÃO
- Personagens de pets (cães e gatos) com contorno escuro (#0D1B1E) GROSSO
  (3 a 4px), cantos arredondados, traços finos para pelos, bigodes e dobras.
- Preenchimento do corpo em degradê cinza (#F4F4F4 para #858585), nunca colorido.
- Um único detalhe de cor por personagem (ex.: coleira em coral).
- Expressão divertida (língua de fora, olhar simpático) e um objeto de humor
  (osso, copo de café, bola).
- O personagem é protagonista: grande, ocupando a lateral ou o rodapé do hero,
  cortado pela borda do container.
- Sem fotos de banco de imagem no hero; se houver fotos em outras seções,
  usar luz natural, tons quentes e foco nos olhos do animal.

## LAYOUT
- Hero em container com cantos arredondados (12 a 16px), fundo em degradê,
  ilustração à direita, título gigante à esquerda, texto curto abaixo
  e frase de apoio no rodapé do hero.
- Botão redondo escuro no canto superior direito do hero (ex.: "Agendar"),
  inspirado em botões flutuantes de sites experimentais.
- Seções em blocos com bordas visíveis, muito respiro e hierarquia clara.
- Fundo da página em #EEF6F3, com os blocos principais em branco ou degradê.
- Grid de 12 colunas, mobile first. O site precisa funcionar muito bem
  no celular.

## COMPONENTES
- Cards de serviço: borda 2px em Tinta, sombra sólida deslocada
  (4px 4px 0 #0D1B1E, sem blur), raio 12px, altura uniforme.
  Título em Archivo Black 20px, link de ação "Verbo →" no rodapé do card.
  Cores dos cards: Turquesa, Coral e Tinta (com sombra turquesa).
- Botão primário: fundo coral, borda 2px Tinta, texto Tinta, raio 999px
  ou 12px, sombra sólida ao estilo dos cards.
- Botão secundário: fundo Tinta, texto Branco.
- Inputs: fundo branco, borda 2px Tinta, raio 12px, foco com anel turquesa.
- Tags e badges: pílulas pequenas com borda 2px Tinta.
- Ícones: traço outline grosso (2px), mesmo peso do contorno das ilustrações.

## MOVIMENTO E INTERAÇÃO
- Microinterações suaves: a ilustração reage ao rolar a página ou ao passar
  o mouse (orelha mexe, língua balança, rabo abana).
- Cards sobem 2px e a sombra sólida diminui ao passar o mouse.
- Transições de 150 a 250ms, ease-out. Nada exagerado nem que atrapalhe a leitura.

## TOM DE VOZ
Caloroso, divertido e confiável. Frases curtas, verbos de ação nos botões
("Agendar horário", "Ver especialistas", "Ir para a loja").
Exemplo de headline: "Cuidado com personalidade".

## EVITAR
- Preto puro (#000) e cinzas neutros frios.
- Mais de uma cor de destaque por tela além do coral.
- Gradientes coloridos nas ilustrações (o degradê dos personagens é só cinza).
- Sombras suaves e borradas; usar apenas sombras sólidas deslocadas.
- Patinhas, ossinhos e corações como decoração genérica espalhada.
- Fontes arredondadas infantis no lugar de Archivo Black e DM Sans.
- Layout hospitalar, branco e frio, sem personalidade.

## ENTREGA
Gere primeiro um style guide (paleta, tipografia, componentes) e depois
a home page completa seguindo estas regras, com HTML/CSS responsivo.

## STACK
- React + Vite + Tailwind CSS v4. Sem CSS customizado fora do arquivo de tokens;
  todo o estilo via classes utilitárias do Tailwind.
- Use SOMENTE os tokens abaixo. Nunca escreva cores hex ou sombras direto nos componentes.
- Crie componentes reutilizáveis (Button, ServiceCard, Hero, Tag, Input) e
  reaproveite em todas as páginas para manter o código curto.

## TOKENS (src/index.css)
@import "tailwindcss";
@theme {
  --color-turquesa: #17B8A8;
  --color-petroleo: #08434F;
  --color-tinta: #0D1B1E;
  --color-coral: #FF7A59;
  --color-gelo: #EEF6F3;
  --font-titulo: "Archivo Black", Impact, sans-serif;
  --font-texto: "DM Sans", sans-serif;
  --shadow-solido: 4px 4px 0 #0D1B1E;
  --shadow-solido-turquesa: 4px 4px 0 #17B8A8;
}

## EXEMPLOS DE USO
- Hero: bg-linear-to-b from-turquesa to-petroleo rounded-2xl
- Título: font-titulo text-7xl uppercase leading-[0.9] tracking-tight text-tinta
- Card: bg-turquesa border-2 border-tinta shadow-solido rounded-xl
        hover:-translate-y-0.5 transition
- Botão primário: bg-coral border-2 border-tinta rounded-full text-tinta shadow-solido

## ENTREGA
1. Configurar o projeto e o arquivo de tokens.
2. Criar os componentes base.
3. Montar a home completa, mobile first.


