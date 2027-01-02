# Caminho para produto — Nomos para escritórios reais

**Estado em 21/12/2026:** o TCC foi concluído, e o Nomos passa a ser desenvolvido como produto. Este documento é a direção do projeto: o que já existe, o que falta para atender escritórios e o que fica de fora. O detalhe técnico está no [plano de implementação](../plano-implementacao.md), e a evolução do corpus, em [modificações futuras](modificacoes-futuras.md).

## Antes de receber dados reais de clientes

O repositório ainda não resolve estes pontos:

- revisar com o provedor o tratamento dos dados enviados ao Gemini (seção “Requisitos de produto além do corpus”);
- cifrar os volumes do banco no servidor;
- ativar no servidor o backup, a rotação de chaves e o limite de taxa, que já estão prontos no repositório ([operação segura](operacao-segura.md));
- concluir a revisão jurídica das perguntas e das respostas ([avaliação do MVP](avaliacao-mvp.md)).

## Quais fontes do Planalto entram

A premissa do corpus continua a mesma: cobertura útil, **curada e verificável**, e não a importação indiscriminada de tudo o que o Planalto publica.

| Categoria do Planalto | Decisão | Motivo |
|---|---|---|
| Constituição | Incluída | CF, ADCT e as regras de transição da EC 141/2026. |
| Códigos | Incluídos | CC, CDC, CLT, CP, CPC, CPP e CTN; são as fontes mais consultadas. Os demais entram por área. |
| Leis | Incluir por área | Dezenas de milhares de leis, a maioria irrelevante para a prática (denominações, datas comemorativas). Entram as leis centrais de cada área atendida. Já incluídas: LGPD, Benefícios do INSS (8.213/1991), LOAS (8.742/1993), alienação fiduciária (DL 911/1969 e 9.514/1997), Juizados Especiais (9.099/1995), Inquilinato (8.245/1991), Maria da Penha (11.340/2006), ECA (8.069/1990), Alimentos (5.478/1968), Pessoa Idosa (10.741/2003), Execução Fiscal (6.830/1980), Drogas (11.343/2006), Execução Penal (7.210/1984), Racismo (7.716/1989) e Falências (11.101/2005). |
| Decretos | Incluir os regulamentares | Apenas os que regulamentam as leis incluídas. |
| Medidas Provisórias | Incluir com status | Necessárias na prática, mas caducam em até 120 dias. Exibir sempre o estado: em vigor até data, convertida em lei ou caducada. |
| Projetos de Lei e PECs | Recurso separado | Não são direito vigente. Podem alimentar um acompanhamento legislativo com alertas, nunca fundamentar respostas. |
| Mensagens de Veto | Não incluir | Valor histórico, não normativo. |
| Alvará, Carta Régia, Carta de Lei | Não incluir | Atos do período imperial. |
| Consulta Pública, Resenha Diária | Não incluir | Não são normas. |
| Legislação COVID-19 | Não incluir por padrão | Quase toda temporária e sem vigência atual. |

## Cobertura por área de atuação

- Organizar o corpus por área (cível, trabalhista, tributário, penal, empresarial, consumidor): código, leis principais e decretos regulamentares de cada uma. A cobertura cresce conforme a demanda dos clientes, não conforme as categorias do site.
- Prever legislação estadual e municipal para áreas que dependem dela (ICMS, ISS, normas locais). Essas fontes não estão no Planalto e exigem coleta própria.
- Mostrar na interface o que está coberto em cada área e abster-se quando a pergunta depender de norma ausente.

## Jurisprudência como prioridade

- Súmulas e decisões do STF, STJ e TST são consultadas pelos advogados com mais frequência do que o texto legal. Com os códigos no corpus, é a próxima expansão, e não uma etapa adiada.
- **Primeira etapa, em 02/01/2027:** as súmulas vinculantes do STF entraram no corpus, com navegação, busca, citação no chat e uso nos casos. **Segunda etapa, na mesma data:** as 676 súmulas do STJ, tiradas do PDF oficial. A próxima são as súmulas comuns do STF e as do TST; as decisões ficam para depois.
- As súmulas são atualizadas à mão, porque o site do STF recusa acesso automático e o PDF do STJ passou um ano sem versão nova. Falta um canal autorizado, como um pedido de acesso aos dados, antes de crescer para milhares de itens.
- Manter as regras já previstas no plano: formato de citação próprio, metadados de tribunal e julgamento, estado `superada` e tratamento do conteúdo como dado não confiável.

## Fonte de dados e atualização

- **Fonte do texto: Planalto, com o Senado como conferência.** O LexML foi avaliado e descartado como fonte: ele define os identificadores URN, mas não serve o texto das leis. O Planalto foi a fonte mais completa na [comparação](superpowers/plans/2026-12-21-corpus-outras-legislacoes.md). O limite continua sendo a escala, porque cada página tem um HTML próprio e a primeira importação de cada lei exige conferência manual.
- **Atualização automática: feita.** O serviço `atualizador` confere o Planalto a cada 24 horas, recusa páginas incompletas e publica texto e índice juntos; a tela avisa quando uma lei não pôde ser conferida. As versões já citadas permanecem imutáveis e acessíveis. Falta monitorar o Diário Oficial, para não depender do prazo do Planalto.
- **Vigência como funcionalidade central:** exibir desde quando cada redação vale e permitir consulta histórica (`as_of`), já que fatos antigos são julgados pela lei da época. O HTML do Planalto preserva as redações anteriores em blocos riscados (`<strike>`), que podem alimentar esse histórico.

## Requisitos de produto além do corpus

- **Geração hospedada com contrato adequado:** a API já é de plano pago ([ADR-003](adr/003-geracao-hospedada.md)). Falta confirmar em contrato que os dados não são usados para treinamento e que a retenção é mínima ou nula, por sigilo profissional e LGPD. Isso vale também para os casos confidenciais, cujas perguntas e trechos vão ao Google para gerar os embeddings ([ADR-002](adr/002-embeddings-mvp.md)).
- **Segurança de produção:** criptografia dos volumes do banco e ativação, no servidor, da rotina de [operação segura](operacao-segura.md).
- **Planos: revisar os limites depois de decidir os preços.** Desde 22/12/2026, cada usuário tem um plano com cota de perguntas: Essencial 25 por dia e 300 por mês, Profissional 70 e 1.000, Escritório 180 e 3.000. Os números são provisórios. Na revisão, considerar o custo real por pergunta (cerca de US$ 0,007 no comum; estimativa de até US$ 0,45 num caso enorme), se casos grandes devem gastar mais cota, se uma resposta que falhou deve devolver a pergunta e se a tela deve mostrar quanto resta.
- **Conformidade:** contrato de tratamento de dados com os escritórios, encarregado de dados (DPO), registro das operações de tratamento e procedimento de resposta a incidentes.
- **Responsabilidade:** deixar explícito que a ferramenta apoia a pesquisa e não substitui parecer jurídico; verificar as normas da OAB sobre uso de IA e publicidade.

## O que a arquitetura atual já resolve

URN estável por dispositivo, versões imutáveis do texto, citações ligadas a evidências com hash, abstenção como estado de resposta, isolamento por caso com RLS e modo confidencial sem resposta gerada por modelo. A atualização automática das leis também está pronta. As frentes que faltam são **segurança e contratos para dados reais, revisão jurídica e jurisprudência**.
