# Cuphead 3DS — execução do checklist (evidência verificada em 2026-12-09)

## Objetivo e regra de aceite

Port nativo do jogo original, sem confundir execução isolada de instruções CIL em ARM11/Unicorn com execução do Unity completo, inicialização completa do jogador ou gameplay no 3DS. Não afirmar `.cia` jogável sem teste do ciclo integral no hardware. Recursos proprietários vêm apenas da instalação legal do usuário, são processados localmente e não são publicados nos artifacts públicos.

## Evidências confirmadas

- [x] [ARM11 constructors run 48403581682](https://github.com/rodaich/cuphead3ds/actions/runs/48403581682): JumpManager, DashManager, HitManager, AbstractLevelPlayerComponent.OnAwake, direção e Trilean2, Properties, VelocityManager e List<Force>, DirectionManager com quatro Hit.Reset, PlatformManager e List<Transform>.
- [x] [Asset tools run 48403581670](https://github.com/rodaich/cuphead3ds/actions/runs/48403581670): pipeline Python, testes do conversor, compilação do preview `.3dsx`, AOT ARM11; artifacts de preview e conversor Windows disponíveis.
- [x] [Source analysis run 48403581656](https://github.com/rodaich/cuphead3ds/actions/runs/48403581656): auditoria original executada, relatórios gerados. Isto **não** comprova comportamento de fases.
- [ ] `LevelPlayerMotor.OnAwake` completo, com estado final e interações reais do runtime.
- [ ] `Start` + `FixedUpdate` originais rodando em contexto de uma fase.
- [ ] Uma fase original jogável em Azahar e no console físico.
- [ ] Jogo inteiro e builder de `.cia` reproduzível.

## Sequência de implementação — dependências explícitas

### 1. Fechar inicialização original

- [ ] **DirectionManager:** capturar todos os métodos invocados por `LevelPlayerMotor.OnAwake`, validar identidades/offsets e efeitos de estado; não confundir o construtor e resets já executados com conclusão de todo `OnAwake`.
- [x] **PlatformManager construtor isolado:** já passou em ARM11, incluindo criação de `List<Transform>`.
- [ ] **PlatformManager integração:** resolver referências Unity `Transform`, plataformas, chão e callbacks sem placeholders que retornem sucesso artificial.
- [ ] **BoundsManager:** identificar metadados exatos do tipo e campos, compilar construtor e métodos chamados, testar limites reais da cena.
- [ ] **Eventos de dano:** mapear inscrição/desinscrição, delegates e despacho; instrumentar contagem de handlers e estado pré/pós-dano.
- [ ] **OnAwake end-to-end:** executar a rotina real completa e salvar snapshot determinístico; falhar explicitamente em qualquer chamada externa/virtual sem implementação e em estado divergente.

### 2. Um ciclo de fase real

- [ ] Resolver métodos `Start`, `Update`, `FixedUpdate` e dependências transitivas, incluindo chamadas externas e virtuais.
- [ ] Implementar camada de serviços Unity necessária: `Time.fixedDeltaTime`, `Input`, `Transform`, `Rigidbody2D`, colisão/ground contacts, eventos.
- [ ] Introduzir gravação/reprodução com entradas e frame/tick fixos, comparando estado original e port a cada tick.
- [ ] Comparar sequência: mover, parar, pular, dash, disparar, receber dano, invulnerabilidade, morte/retry.

### 3. Recursos e execução no 3DS — em paralelo

- [ ] Extrair somente a fase selecionada e suas dependências da instalação original; guardar manifesto de origem, hash, dimensões, dependências e orçamento de memória.
- [ ] Converter atlas/texturas para formatos PICA200 (suportados por Citro3D/Citro2D), conservar ordem de animação e transparência.
- [ ] Integrar áudio original convertido e reproduzido no NDSP; testar latência e consumo de memória.
- [ ] Construir `.3dsx` com dados locais; validar boot, renderização, controles, física e fim de fase no Azahar.
- [ ] Perfilar Old 3DS e New 3DS separadamente; nenhuma passagem de CI de host vale como teste físico.

### 4. Conclusão do jogo e entrega

- [ ] Generalizar para menus, mapa, todas as fases/chefes, progressão, persistência, retry/save/load.
- [ ] Builder local reproduzível e validado com instalação limpa produz `.cia` + pasta de SD, sem redistribuir conteúdo do jogo.
- [ ] Testar instalação, boot, fases, progressão e saves em 3DS físico.

## Critério para marcar um item como concluído

Anexar: commit SHA, versão/identidade da DLL, job Actions/artefato, resumo de PASS com asserts relevantes, ambiente (Unicorn/Azahar/Old 3DS/New 3DS) e, para gameplay, trace reprodutível. Sem isso, o item permanece aberto.

## Trabalho técnico imediato

1. Usar `cuphead_boot_edges.py` e o índice CIL da instalação original para levantar as fronteiras de chamadas de `LevelPlayerMotor.OnAwake`, `BoundsManager` e registro de dano.
2. Adicionar testes AOT unitários para os alvos reais extraídos, preferindo comportamento e offsets verificados a implementações supostas.
3. Criar harness diferencial de tick com serialização de estado e falha automática para divergência.
4. Em paralelo ampliar o manifesto de recursos da primeira fase. Priorizar obtenção de **uma fase original jogável** antes de alegar suporte ao jogo inteiro.

Esta checklist documenta evidência e execução pendente: não substitui commits de implementação nem testes físicos.
