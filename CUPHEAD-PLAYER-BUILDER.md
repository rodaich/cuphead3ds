# Cuphead player asset builder (diagnostic-driven)

The uploaded diagnostic identifies Unity **2017.4.9f1** and the exact player atlas bundle:
`Cuphead_Data/StreamingAssets/AssetBundles/atlas_player`.

It contains the following verified player Sprite sequences:

| Animation | Exact name pattern | Count |
|---|---|---:|
| Idle | `cuphead_idle_0001` … `cuphead_idle_0005` | 5 |
| Run | `cuphead_run_0001` … `cuphead_run_0016` | 16 |
| Jump | `cuphead_jump_0001` … `cuphead_jump_0008` | 8 |
| Straight shooting | `cuphead_shoot_straight_0001` … `cuphead_shoot_straight_0003` | 3 |

The builder selects only these exact patterns from `atlas_player`. It intentionally excludes Mugman, dust effects, run-and-shoot variants and other similarly named effects, preventing unrelated sprites from being assigned to Cuphead's four preview animation states.

## Windows

Install Python dependencies:

```powershell
py -m pip install UnityPy Pillow
```

Run the player asset builder:

```powershell
py tools\builder_cli.py cuphead player-build "C:\Path\To\Cuphead" --output build\cuphead-player --tex3ds "C:\devkitPro\tools\bin\tex3ds.exe" --preview-3dsx "C:\Path\To\cuphead_preview.3dsx"
```

The game path may be either the installation folder containing `Cuphead_Data` or the `Cuphead_Data` folder itself. The preview 3DSX is optional if only asset extraction and conversion are required. To compile the preview from source, install/configure devkitPro and add `--build-preview`.

Output:

- `png/idle_*.png`, `png/run_*.png`, `png/jump_*.png`, `png/shoot_*.png`
- `t3x/*.t3x`
- `cuphead-player-sprites.json`
- `cuphead-build-report.json`
- `sdcard/3ds/Cuphead3DS/` with T3X files, animation manifest and optional 3DSX

Copy the contents of the generated `sdcard` folder to the root of the Azahar virtual SD card or a 3DS SD card.

## Scope and honesty about status

This is an actual Cuphead-specific asset builder using the user's local Unity data. It produces a deterministic player-animation asset package and a native 3DS renderer/input preview when a preview 3DSX is supplied or compiled.

It does **not** yet reconstruct Unity scenes or custom MonoBehaviour gameplay, and it does not create a playable full-game CIA. The diagnostic inventory contains 21,183 GameObjects, 14,099 MonoBehaviours, 6,043 AnimationClips and 4,012 AudioClips; these systems require additional reverse-engineering and native runtime implementation. Asset conversion alone cannot turn the preview into the complete game.

## Preparar a tela de título a partir de uma instalação local

Este fluxo lê a instalação original sem usar os links privados do GitHub. Não
baixa o jogo, não altera a instalação e não gera um executável jogável.

```powershell
py -m pip install UnityPy Pillow dnfile dncil
py -m tools.cuphead_builder.cuphead_prepare_local_title "C:\Jogos\Cuphead" --output "C:\Cuphead-Privado\title-prep"
```

Use uma pasta de saída nova, fora da instalação, com a pasta pai já criada.
Se os AssetBundles originais da mesma versão estiverem em outra pasta, acrescente
`--bundle-root "C:\Cuphead-Privado\AssetBundles"`. A opção `--managed-methods`
reaproveita o arquivo privado `CUPHEAD-MANAGED-METHODS.jsonl` da mesma instalação;
a auditoria precisa incluir o SHA-256 da DLL em cada linha do jogo. Para relatórios
antigos sem esse campo, omita a opção: a ferramenta extrai o CIL da instalação
local em uma pasta temporária.

O resultado separa os dados do SD (`sd/3ds/cuphead3ds/title`) das fontes nativas
e dos relatórios privados (`private`). Não publique essas pastas. Este passo
prepara texturas, bundles e áudio; não valida inicialização no Azahar, não gera
`.cia` e não substitui a implementação do runtime.

Para preparar também a cena de abertura original (cena 0), coloque
`arm-none-eabi-gcc` e `picasso` do devkitPro no PATH e instale as
dependências de validação ARM11. Use uma saída nova:

```powershell
py -m pip install pyelftools unicorn
py -m tools.cuphead_builder.cuphead_prepare_local_title "C:\Jogos\Cuphead" --output "C:\Cuphead-Privado\opening-prep" --prepare-opening --arm11-cc arm-none-eabi-gcc --picasso picasso
```

A cena 0, o catálogo e os programas do efeito ficam em `private/opening`.
Se a cena tiver páginas de textura, `boot-pages.bin` vai para
`sd/3ds/cuphead3ds`. Este modo não captura um quadro ao vivo, não inclui a
montagem do runtime e não comprova que a abertura apareceu no Azahar.

Em um Windows com a instalação **oficial e confiável** do Cuphead, adicione
`--link-opening-core --observe-original-levels` para validar a tabela
original de fases no Mono que acompanha o jogo e incluí-la no objeto ARM11.
Esse modo é opcional: carrega a DLL do Mono em um processo isolado, não abre
o executável do jogo e requer Python com a mesma arquitetura (x86 ou x64).
O comprovante fica em mais uma área temporária privada e só é aceito se
corresponder às DLLs da instalação. Não use esse modo com arquivos de origem
desconhecida. Como alternativa, forneça um comprovante existente com
`--levels-receipt`; não use as duas opções juntas. Isso ainda não gera um
pacote executável.

Para incluir o pacote Screen-FX, acrescente `--screen-fx-order` com o
`screen-fx-order.private.json` produzido pelo observador Windows da mesma
instalação e `--crunch-decoder` com o executável preparado pelo módulo
`tools.cuphead_builder.cuphead_start_fx_bc3`. Não é possível substituir
a observação pela ordem dos arquivos no bundle. O modo offline confere
a DLL e o bundle, restaura os níveis de textura e salva
`sd/3ds/cuphead3ds/opening-screen-fx.bc3`. O catálogo e os hashes
permanecem em `private/opening`; nenhum desses dados deve ser publicado.

Na linkedição privada da abertura, o arquivo `opening-screen-fx.bc3`
é obrigatório. Coloque-o na pasta de entradas de `original-startup.json`
e informe seu SHA-256 em `opening_screen_fx_sha256`. A linkedição valida o
arquivo antes e depois da compilação e o inclui na pasta SD resultante.

O pacote final exige que o provider monte a câmera e o arquivo original de
efeitos pela entrada conjunta do SDK, use a apresentação para a câmera
inicial da abertura e desmonte esses serviços pela entrada conjunta, antes de
liberar a GPU.
A montagem da cadeia de efeitos instala o `CheckResources` do mesmo material
Grain usado na inicialização da câmera. Não preencha `opening.resources`
separadamente. A cadeia também exige que o provider aplique a mudança de
filtro à textura usada pelo jogo e confirme o valor no próprio objeto;
alterar apenas uma cópia não é suficiente. Quando o arquivo de páginas do título estiver presente, o
provider também precisa usar a montagem, apresentação e desmontagem do SDK.

O provider também precisa agendar o `StartScreen.Update` original na ordem
de callbacks da tela de título. O relógio da abertura vem dos ticks reais
do 3DS, convertidos por `cup_device_boot_clock_3ds_bind`, com o tempo
escalado fornecido pela compatibilidade Unity. Inclua o
`private/opening/boot-time.c` gerado a partir do TimeManager original no
objeto privado `original-data.o`, junto do tipo de clipe gerado em
`private/opening/title-clip-type.c`. O banco do título pode agora materializar
a identidade dos clipes originais autenticados, mas isso não inicia a
reprodução nem completa o carregador gerenciado. Inclua o trecho gerado
`private/opening/title-clip-completion.c`, `private/opening/title-clip-cache.c` e
`private/opening/title-clip-operations.c`
em `original-methods.o`. O cache atende somente aos nomes originais do
pré-carregamento da abertura; não substitui um Dictionary genérico da Unity. Esse trecho
publica o clipe no cache, chama os callbacks e retira a operação após o
carregamento assíncrono real. A política aceita escala 1 e duração abaixo
do limite do jogo, com os valores efetivos confirmados no quadro; atrasos e
outros modos ainda precisam de validação, não usam valores inventados. Use o código gerado em
`private/opening/title-update.c` no objeto privado `original-methods.o`.
O despacho só roda no quadro ativo do título, dentro do ciclo de input.

O manifesto `cuphead-original-startup-link-v58` também exige o SHA-256
do `private/title-sd.json` em `title_sd_sha256`. Coloque esse inventário e uma
pasta `title/` com os subdiretórios preparados `bundles/` e `music/` ao lado de
`original-startup.json`. O empacotador verifica a DLL, todos os tamanhos e
hashes registrados e copia somente esses arquivos para `sd/3ds/cuphead3ds/title/`.
`title-pages.bin` continua em uma entrada separada do manifesto. O inventário
fica fora do SD. Isso não substitui a validação do jogo no Azahar.

## Menu, levels, enemies and bosses: next native-runtime data stage

The full diagnostic also reports **21,183 GameObjects, 14,099 MonoBehaviours,
6,043 AnimationClips and 4,012 AudioClips**. These are the content/logic
inventory the next stage must resolve. The old TMN3DS runtime is not a drop-in
Cuphead engine: its menu and stage readers expect the TMNT-specific `TMNU`
and `TSTG` binary formats.

Generate a Cuphead-specific catalog from every AssetBundle:

```powershell
py tools\builder_cli.py cuphead catalog "C:\Path\To\Cuphead" --output build\cuphead-content-catalog
```

The catalog writes:

- `cuphead-gameplay-catalog.json`: objects, names, bundle/path IDs, selected
  component fields and GameObject/Transform links
- `cuphead-gameplay-catalog.csv`: searchable object index
- `cuphead-gameplay-catalog-summary.json`: counts by type and category

The category labels (menu/UI, player, enemy, boss, level environment, animation
and audio) are discovery hints based on bundle/object names, not confirmed
gameplay semantics. The next required engineering work is to resolve
MonoBehaviour script IDs against the game's `Assembly-CSharp.dll`, extract
scene/prefab references and animation event data, then implement the native
Cuphead menu, world map, level scripting, enemy/boss state machines, collision,
projectiles, audio and save flow. The catalog is an input to that work; it does
not claim those runtime systems already exist.

Para compilar separadamente as rotinas originais de inicialização para ARM11,
use a instalação já preparada e uma saída privada nova:

```powershell
py -m tools.cuphead_builder.cuphead_private_start_methods "C:\Jogos\Cuphead" --private-output "C:\Cuphead-Privado\original-start-methods.o"
```

O comando valida as DLLs, o prefab original e a sequência de abertura no
teste ARM11 antes de emitir o objeto relocável. Ele inclui o `Awake`, o
`Start`, o acesso às preferências e a preparação do prefab, mas não inclui
os serviços vivos do renderizador, a montagem de cenas ou o executável.
Não use a prova como se fosse o port ou a captura no Azahar.

### Preparar a observação local no Windows

Se o download privado da CI estiver indisponível, uma instalação limpa obtida
pela loja oficial pode ser copiada para uma pasta de trabalho nova:

```powershell
python -m tools.cuphead_builder.cuphead_boot_audio_windows_inputs "C:/cuphead-observacao-privada" --local-install "C:/Jogos/Cuphead"
```

O comando apenas copia os arquivos necessários. Não abre o jogo, não precisa
dos links da CI e não publica os arquivos. A identificação da DLL confirma a
edição esperada, não autentica o executável nativo: use uma instalação confiável
verificada pela sua loja. A observação em Windows vem depois, em ambiente
isolado; essa cópia não gera um port nem valida o Azahar.
