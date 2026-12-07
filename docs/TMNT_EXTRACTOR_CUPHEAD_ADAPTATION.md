# Adaptação dos extratores TMNT para Cuphead

## Resultado da análise

Os extratores existentes não podem ser apontados diretamente para a instalação do Cuphead. Eles pertencem a duas camadas diferentes:

| Ferramenta TMNT | Dependência/formato | Decisão para Cuphead |
|---|---|---|
| `tools/TMNTExtract/Program.cs` | Inicializa o motor Paris e assemblies do TMNT | Não reutilizar como leitor. Cuphead é Unity/Mono, não Paris Engine |
| `GameData.cs` | Desserializa `.pbn/.zpbn` via `BinaryContentManager` | Incompatível com UnityFS e SerializedFiles |
| `LevelExport.cs`, `StageExport.cs`, `MenuExport.cs` | Tipos de cena, objetos e níveis do TMNT | Não reutilizar os modelos de dados; só a ideia de exportar dados normalizados |
| `SoundExport.cs` | API de áudio do Paris/FNA | Não lê AudioClip do Unity |
| `build_romfs.py` | Orquestra TMNTExtract e packers TMNT | Não usar como builder Cuphead |
| `pack_*.py` | Formatos binários próprios do TMN3DS e JSONs específicos do TMNT | Reaproveitar algoritmos genéricos após separar schemas, não executar com JSON Cuphead |
| `tools/cuphead_builder/unitypy_inventory.py` | UnityPy, UnityFS e objetos serializados | Base correta para Cuphead |
| `unitypy_export_sprites.py` | Exporta Sprite Unity para PNG local | Base correta para o primeiro teste visual |

## Por que a troca direta falha

O `TMNTExtract.csproj` exige `ParisEngine.dll`, `ParisSerializers.dll`, `TMNT.exe` e `FNA.dll`. O programa configura `PROJECT_NAME = "TMNT"`, cria um `GameContextManager` Paris e carrega `Global/EngineSettings.zpbn` e `Global/GameSettings.zpbn`. Isso não corresponde à estrutura do Cuphead.

O Cuphead desta instalação foi identificado como Unity 2017.4.9f1. Seus recursos estão em bundles UnityFS e SerializedFiles. A leitura deve ser feita com UnityPy ou um leitor Unity equivalente. Os nomes `StageExport` e `MenuExport` não representam formatos universais: dependem das classes do jogo TMNT.

## Implementação adicionada

`tools/cuphead_builder/cuphead_asset_pipeline.py` é o primeiro orquestrador Cuphead. Ele:

1. aceita um bundle UnityFS ou diretórios que contenham bundles;
2. usa o leitor UnityPy já presente no projeto;
3. seleciona os prefixos Cuphead idle, run, jump e shoot;
4. exporta PNGs e preserva metadados de nome, path_id, bundle e dimensões;
5. grava `cuphead-player-assets.json` com contagens, dimensões e erros;
6. mantém todos os recursos extraídos na pasta local de saída, nunca no Git.

### Comando Windows

Instale as dependências:

```powershell
py -m pip install UnityPy Pillow
```

Execute sobre o bundle do jogador:

```powershell
py tools\cuphead_builder\cuphead_asset_pipeline.py "D:\Games\Cuphead-SteamRIP.com\Cuphead\Cuphead_Data\StreamingAssets\AssetBundles\atlas_player" -o build\cuphead_player_probe
```

Para extrair os sprites e tentar compilar o primeiro executável de teste (execute no terminal MSYS2/devkitPro, com `make`, devkitARM, libctru, citro2d e tex3ds disponíveis):

```powershell
powershell -ExecutionPolicy Bypass -File tools\cuphead_builder\build_cuphead_smoke.ps1 -CupheadBundle "D:\Games\Cuphead-SteamRIP.com\Cuphead\Cuphead_Data\StreamingAssets\AssetBundles\atlas_player"
```

O script exporta até oito quadros por animação, cria o atlas `.t3s`, converte-o em `.t3x` com `tex3ds` e chama o Makefile isolado. O executável esperado é `tests/cuphead_sprite_test/CupheadSpriteTest.3dsx`. Essa build ainda precisa ser executada no PC com o toolchain instalado e validada no Azahar/console.

Para testar somente uma amostra rápida:

```powershell
py tools\cuphead_builder\cuphead_asset_pipeline.py "D:\Games\Cuphead-SteamRIP.com\Cuphead\Cuphead_Data\StreamingAssets\AssetBundles\atlas_player" -o build\cuphead_player_probe --max-per-prefix 8
```

## O que ainda falta até o primeiro executável Cuphead

- [ ] Executar o pipeline na instalação local e conferir o relatório produzido.
- [ ] Converter os PNGs para textura carregável por Citro3D/PICA200, usando o conversor oficial `tex3ds` ou um conversor validado contra ele.
- [x] Adicionar um alvo isolado `tests/cuphead_sprite_test`: carrega uma spritesheet T3X de RomFS e anima/avança os quadros com Citro2D.
- [ ] Compilar esse alvo com devkitARM e validar o executável gerado.
- [ ] Compilar o `.3dsx` com devkitARM e anexar o artefato de build.
- [ ] Testar no Azahar; depois validar no hardware.

O arquivo `cuphead_sprite_probe.rar` enviado na branch `files` contém 35 PNGs listados anteriormente: 31 entradas armazenadas sem compressão RAR e quatro entradas comprimidas no RAR5 ainda não verificadas. Essa amostra é útil para o renderer, mas não substitui a extração direta do bundle original. Nenhum sprite do jogo deve ser commitado no repositório.

## Estratégia de velocidade

O primeiro alvo não é converter todas as fases nem interpretar todo o código C#. É um vertical slice técnico: extrair 8 a 12 sprites reais, convertê-los corretamente, exibir um quadro no 3DS e animar um ciclo curto. Depois disso, adicionar mais estados do jogador, áudio e dados de fase. Os packers do TMNT só entram no caminho se seus formatos forem desacoplados e houver um conversor Cuphead explícito para cada formato.


## Builder autossuficiente no Windows

O script `tools/cuphead_builder/build_cuphead_smoke.ps1` agora também prepara o ambiente:

- instala/atualiza `UnityPy` e `Pillow` com pip;
- se não encontrar devkitPro, consulta as releases oficiais de `devkitPro/installer`, baixa o Updater oficial e o abre;
- após o usuário selecionar **3DS Development** no instalador, usa o pacman do MSYS2 para instalar `3ds-dev`, `3dstools` e `make`;
- verifica `devkitARM/3ds_rules`, headers de `libctru`, `make.exe` e `tex3ds.exe`;
- executa a extração e tenta compilar o teste `.3dsx`.

O instalador oficial é interativo por segurança e porque o usuário precisa escolher o componente 3DS. O restante da instalação dos pacotes é automatizado pelo pacman. A documentação oficial do devkitPro descreve o Updater como instalador suportado e o grupo `3ds-dev` como stack principal do 3DS; o grupo inclui as bibliotecas centrais libctru/Citro3D/Citro2D. Fontes: https://github.com/devkitPro/installer/releases e https://github.com/devkitPro/pacman-packages.

### Execução simplificada

Também foi adicionado `tools/cuphead_builder/Build-Cuphead3DS.bat`. Dê duplo clique nele, informe o caminho do bundle `atlas_player` e acompanhe a instalação/build. Ele chama o PowerShell Builder.

Se o devkitPro já estiver instalado em outro diretório:

```powershell
powershell -ExecutionPolicy Bypass -File tools\cuphead_builder\build_cuphead_smoke.ps1 -CupheadBundle "D:\Games\Cuphead\Cuphead_Data\StreamingAssets\AssetBundles\atlas_player" -DevkitPro "D:\devkitPro"
```

Para impedir que o script instale/atualize pacotes automaticamente, use `-SkipToolInstall`; nesse modo ele apenas valida o ambiente existente.

O Builder não instala o emulador Azahar, não instala drivers USB/SD e não cria um instalador CIA. O artefato desta etapa é um homebrew `.3dsx` para teste de renderização.


### Windows devkitPro installer input

The Cuphead Windows builder accepts an already-downloaded official Windows updater executable through `-DevkitProInstaller <path-to-exe>`. The macOS `devkitpro-pacman-installer.pkg` is not executable on Windows and is rejected with an explicit message. If GitHub API/download access is unavailable, download the Windows `.exe` from the official [devkitPro installer releases](https://github.com/devkitPro/installer/releases) in a browser, then pass its local path to the builder. The updater still needs access to the devkitPro package repositories to install `3ds-dev`; a GitHub download alone does not bypass an HTTP 403 from those repositories. If pacman is blocked, use a network connection that can reach the official repositories, then rerun the builder.


### Builder portátil com toolchain local

O builder agora prioriza uma instalação devkitPro dentro de `tools/toolchain/devkitPro`. Na primeira preparação, o usuário instala o componente **3DS Development** pelo updater oficial e escolhe exatamente essa pasta como destino. Nas execuções seguintes, o builder detecta o MSYS2/pacman local e usa essa toolchain sem depender de uma instalação global do Windows.

**Importante:** os binários do devkitPro não são armazenados no Git do projeto. Eles são grandes, específicos do Windows e distribuídos pelo projeto devkitPro; por isso o repositório contém o bootstrap e não uma cópia redistribuída do toolchain. Depois de preparar a pasta local, copie a pasta inteira do projeto (incluindo `tools/toolchain/devkitPro`) para outro computador Windows compatível para transportar o ambiente. Não mova apenas a pasta `devkitPro` para outro caminho depois de instalada, pois o MSYS2 e alguns scripts podem conter referências ao caminho original.

A instalação inicial ainda precisa baixar pacotes oficiais. Se o servidor devkitPro responder HTTP 403, a preparação não pode terminar offline: conecte-se por uma rede que consiga acessar os repositórios oficiais e execute o builder novamente. O arquivo macOS `devkitpro-pacman-installer.pkg` não é utilizável no Windows.


### Gerar o pacote ZIP portátil

Depois que a instalação local do devkitPro estiver completa, execute:

    powershell -ExecutionPolicy Bypass -File tools\cuphead_builder\Pack-CupheadPortableBuilder.ps1

Ou dê duplo clique em tools\cuphead_builder\Pack-CupheadPortableBuilder.bat.

O empacotador valida a presença do MSYS2/pacman, devkitARM, compilador ARM, regras 3DS, headers libctru, make e tex3ds. Em seguida gera dist/Cuphead3DS-Portable-Windows.zip, contendo os fontes do builder, o alvo de teste nativo, documentação e a pasta tools/toolchain/devkitPro.

Por segurança e tamanho, o ZIP copia uma lista explícita de fontes e não inclui .git, a instalação do Cuphead, bundles, sprites extraídos, áudio, fases, relatórios locais, builds antigas ou outros dados do usuário. O destino padrão do ZIP é dist/.

O builder portátil ainda exige Python 3 no computador de destino e instala UnityPy/Pillow via pip na primeira execução, portanto o primeiro uso também precisa de acesso ao PyPI. O ZIP não torna a extração/build totalmente offline. A inclusão do devkitPro também não substitui a validação do .3dsx no Azahar e no console.


## Alternativa ao instalador Windows: build com Docker oficial

Se o instalador/pacman do Windows falhar com HTTP 403, não é necessário instalar devkitPro no Windows. O projeto agora oferece um segundo caminho:

1. Instale Docker Desktop para Windows e inicie o mecanismo de containers Linux.
2. Execute `tools\cuphead_builder\Build-Cuphead3DS-Docker.bat`.
3. Informe o caminho local do bundle `atlas_player`.
4. O script extrai os sprites com Python no Windows e compila o teste dentro da imagem oficial `devkitpro/devkitarm:latest`.

A imagem oficial do devkitPro contém o ambiente de desenvolvimento para GBA/DS/3DS e é publicada no Docker Hub. O script baixa a imagem automaticamente se ela ainda não existir. Não é necessário executar o Updater Windows, instalar pacman no host ou configurar DEVKITPRO localmente.

Comando equivalente para compilar manualmente depois de gerar a pasta `tests/cuphead_sprite_test/gfx`:

    docker pull devkitpro/devkitarm:latest
    docker run --rm -v "${PWD}/tests/cuphead_sprite_test:/work" -w /work devkitpro/devkitarm:latest make

O Docker Desktop e a imagem/container precisam estar disponíveis; a primeira execução baixa aproximadamente meio gigabyte de imagem. UnityPy/Pillow continuam sendo instalados no Python do Windows via PyPI para ler o bundle Unity. Portanto esse método contorna o download do toolchain via pacman no Windows, mas não elimina a necessidade de acesso ao PyPI e ao Docker Hub.

A imagem oficial é usada também por projetos 3DS em CI, por exemplo workflows que compilam com `container: devkitpro/devkitarm:...`. O resultado desta etapa continua sendo o executável de teste de sprites, não o jogo completo. Após compilar, valide o artefato no Azahar e depois no console.
