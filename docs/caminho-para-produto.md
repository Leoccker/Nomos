# Caminho para produto — Nomos para escritórios reais

**Estado:** possibilidade de implementação futura, fora do escopo do TCC. Nada aqui foi implementado ou validado. O escopo do trabalho continua definido pelos [requisitos](../../requisitos.md) e pelo [plano de implementação](../plano-implementacao.md); a expansão do corpus prevista para o projeto está em [modificações futuras](modificacoes-futuras.md).

Este documento registra o que mudaria se o Nomos deixasse de ser um protótipo acadêmico e passasse a ser vendido a advogados. A premissa continua a mesma: cobertura útil, **curada e verificável**, e não a importação indiscriminada de tudo o que o Planalto publica.

## Quais fontes do Planalto entram

| Categoria do Planalto | Decisão | Motivo |
|---|---|---|
| Constituição | Incluir | Já é o corpus do MVP. |
| Códigos | Incluir | CC, CDC, CLT, CP e CPC já estão no plano; são as fontes mais consultadas. |
| Leis | Incluir por área | Dezenas de milhares de leis, a maioria irrelevante para a prática (denominações, datas comemorativas). Entram as leis centrais de cada área atendida. |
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

- Súmulas e decisões do STF, STJ e TST são consultadas pelos advogados com mais frequência do que o texto legal. No produto, a jurisprudência viria logo depois dos códigos, e não como etapa adiada.
- Manter as regras já previstas no plano: formato de citação próprio, metadados de tribunal e julgamento, estado `superada` e tratamento do conteúdo como dado não confiável.

## Fonte de dados e atualização

- **Substituir a raspagem de HTML do Planalto por dados estruturados.** Avaliar o LexML Brasil, que publica legislação federal com identificadores URN oficiais, compatíveis com o modelo de URN por dispositivo já adotado. O Planalto passa a servir de conferência, não de fonte primária. A raspagem não escala: proteção anti-robô (que altera o hash a cada download e pode devolver página sem texto), HTML inconsistente e um parser específico por norma.
- **Atualização automática:** monitorar o Diário Oficial, detectar emendas e alterações, gerar nova versão do texto, validar a completude e reindexar sem intervenção manual. As versões já citadas permanecem imutáveis e acessíveis.
- **Vigência como funcionalidade central:** exibir desde quando cada redação vale e permitir consulta histórica (`as_of`), já que fatos antigos são julgados pela lei da época. O HTML do Planalto preserva as redações anteriores em blocos riscados (`<strike>`), que podem alimentar esse histórico.

## Requisitos de produto além do corpus

- **Geração hospedada com contrato adequado:** plano pago do provedor, sem uso dos dados para treinamento e com retenção mínima ou nula. O plano gratuito atual (ver [ADR-003](adr/003-geracao-hospedada.md)) é incompatível com dados reais de clientes, por sigilo profissional e LGPD.
- **Segurança de produção:** criptografia dos volumes do banco e de backups, política de retenção e rotação de chaves, limites de uso por usuário, servidor web de produção no lugar do servidor de desenvolvimento e proxy reverso com limite de taxa.
- **Conformidade:** contrato de tratamento de dados com os escritórios, encarregado de dados (DPO), registro das operações de tratamento e procedimento de resposta a incidentes.
- **Responsabilidade:** deixar explícito que a ferramenta apoia a pesquisa e não substitui parecer jurídico; verificar as normas da OAB sobre uso de IA e publicidade.

## O que a arquitetura atual já resolve

URN estável por dispositivo, versões imutáveis do texto, citações ligadas a evidências com hash, abstenção como estado de resposta, isolamento por caso com RLS e modo confidencial sem saída de dados. A transição para produto depende principalmente de três frentes: **fonte estruturada (LexML), atualização automática e jurisprudência**.
