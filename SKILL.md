---
name: imagem-para-material
description: Transforma qualquer imagem (arquivo, URL direta de imagem ou imagem anexada no chat) em um material Corona 15 pronto para o 3ds Max, com cor sem luz embutida, rugosidade, normal, tile sem emenda, tamanho real e CoronaPhysicalMtl configurado. Use quando o usuário pedir para criar um material/textura a partir de uma foto, imagem da internet, print de referência ou recorte de um render.
---

# Imagem para Material Corona

Converte uma foto em material Corona 15 já configurado e entrega um `.ms` que o usuário roda no 3ds Max aberto
(Scripting > Run Script). Nunca altera nem salva o .max.

Arquivos (`$S` = pasta `scripts` desta skill):
- `$S\imagem_para_material.py` – processa a imagem e gera mapas + `.ms` (Python com Pillow, numpy, scipy).
- `$S\preview_material.ps1` / `preview_material.ms` – prévia opcional (esfera + caixa + plano) no 3ds Max sem interface.

## Fluxo

### 1. Fonte da imagem
- Arquivo local, ou **URL direta da imagem** (termina em .jpg/.png/.webp), ou imagem anexada no chat (use o caminho
  `source:` que o sistema informa; se o arquivo já não existir, peça para o usuário reenviar).
- Link de **página** (Behance, Pinterest, Google Imagens) não funciona: o site devolve HTML, 403 ou 429. A ferramenta avisa.
  Peça ao usuário para abrir a imagem > botão direito > "Copiar endereço da imagem", ou salvar o arquivo e passar o caminho.
- Foto de uma cena inteira (render de referência): use `--recorte x0,y0,x1,y1` (frações 0-1 ou pixels) para pegar só a área
  do material. Funciona mal com perspectiva forte, reflexos ou resolução baixa; avise o usuário.

### 2. Decidir nome, tipo e tamanho real
- `--nome` vira o nome do material (`IM_<nome>`). `--tipo` (padrão `auto`, deduzido do nome): `madeira`, `madeira_laqueada`, `mdf_fosco` (MDF/BP unicolor fosco, rug 0.55–0.68),
  `marmore`, `granito`, `pedra`, `concreto`, `tijolo`, `ceramica`, `metal`, `metal_polido`, `tecido`, `couro`, `cortica`, `generico`.
  O tipo define faixa de rugosidade, IOR, metal, relevo e extras (SSS no mármore, sheen no tecido).
- `--tamanho-cm` = **largura real que a imagem inteira cobre**, em cm. Se o usuário não souber, use o padrão do tipo e avise
  que o tamanho é uma estimativa (no `.ms` basta editar `LARG_CM` e rodar de novo).

### 3. Gerar
```powershell
python -I "$S\imagem_para_material.py" "<arquivo-ou-url>" --nome "Carvalho claro" --tipo madeira --tamanho-cm 100
```
Opções: `--sem-tile` (padrão é tornar repetível pelas bordas), `--delight 0..1` (remove gradiente de luz/vinheta; padrão 0.7),
`--bump` (multiplica o relevo), `--max-px` (padrão 4096), `--saida`, `--ms-dir`.

**Padrão que se repete (papel de parede, jacquard, azulejo estampado): use `--periodo auto`.** Ele acha o período do desenho
(autocorrelação + ajuste sub-pixel), reamostra para períodos inteiros e faz a média de todas as cópias: tile perfeito, sem
leque/motivo cortado, menos ruído; depois restaura contraste e saturação da foto e aplica realce leve (`--nitidez`, `--tile-px`).
Nesse modo `--tamanho-cm` é a largura de **uma repetição horizontal** do desenho. Precisa de ≥ ~2 repetições em cada sentido
(senão pede `--recorte`). Ex. validado (papel de parede de leques art déco, jpg 668x768):
```powershell
python -I "$S\imagem_para_material.py" "<foto>" --nome "Papel de parede aveludado" --tipo veludo --periodo auto --tamanho-cm 26 --delight 0.3 --bump 2.5
```
`--tipo veludo` liga `sheen` (0.3, cor derivada da cor média) e rugosidade 0.6–1.0 (fios mais lisos que o pile).
Saída padrão: `Documentos\Materiais_Corona\material_<nome>.ms` (ou a pasta da variável `IMAGEM_MATERIAL_SAIDA`) e mapas em
`<saída>\Materiais_Corona\<nome>\` (`_cor`, `_rugosidade`, `_normal`, `_altura`, `_prancha`, `_origem`, `_parametros.json`).
A ferramenta imprime `OK ...`, `PRANCHA`, `SCRIPT` e linhas `AVISO` (imagem pequena, muito alongada). Repasse os avisos.

### 4. Conferir (sempre)
Abra `_prancha.png` com Read: à esquerda a cor repetida 2x2 (procure emendas e manchas grandes repetidas), à direita cor,
rugosidade, normal e altura. Se sobrar gradiente de luz: `--delight 1.0`. Se for padrão estruturado e repetido: `--periodo auto`
(a mistura de bordas cria fantasmas em padrões regulares); se não houver repetição clara (azulejo único), `--sem-tile`.
Texturas estocásticas (madeira, concreto, pedra, tecido liso) funcionam bem com o tile de bordas padrão.

### 5. Prévia (opcional, antes de entregar)
```powershell
& "$S\preview_material.ps1" -Material "<material_x.ms>" -Out "<pasta>\previa.png"
```
Recusa rodar se houver um 3ds Max aberto (máquina de 16 GB; nunca rodar duas instâncias). Leia `previa.png.txt` (`STATUS: OK`)
e abra o PNG. Testado em 29/11/2026. A luz padrão (0.03, calibrada para cinza 50% sair em tom médio) é só para ver o material;
não representa a exposição da cena do usuário. Materiais escuros estouram com luz maior (0.06+ deixou nogueira e vermelho pálidos).
Caminhos vão ao 3ds Max com barras normais (`\t` virava tabulação).

### 6. Entregar
Diga o caminho do `.ms`, que ele roda com os objetos selecionados (aplica o material, cria mapeamento real-world onde não houver
UVW e deixa o material no slot ativo; também salva uma biblioteca `<nome>.mat` ao lado dos mapas), o tamanho real assumido e os avisos.
Os mapas ficam referenciados por caminho absoluto: não mover a pasta `Materiais_Corona`.

## Fatos comprovados em teste (Corona 15 / 3ds Max 2027), não mude sem retestar
- Nomes reais em `CoronaPhysicalMtl`: `baseColor`, `baseTexmap`, `baseRoughness`, `baseRoughnessTexmap(On/MapAmount)`,
  `baseIor`, `metalnessMode` (0 dielétrico, **1 metal**), `baseBumpTexmap`, `sssAmount`, `sheenAmount`. **Não existem** `roughness`, `IOR`, `metalness`.
- `CoronaBitmap` com `realWorldScale = true`: `uvwScale = [larg, alt, 1]` é o tamanho de **uma repetição** em unidades da cena
  (50 cm em plano de 100 cm dá 2x2). Converter com `(cm/100) * units.decodeValue "1m"`.
- Só a cor é decodificada como sRGB. Rugosidade e normal o Corona lê como dado linear sozinho: **não** mexa em `gamma`/`colorSpace`
  (testado: não têm efeito). Rugosidade: usar `baseRoughness = 1.0` com mapa e `MapAmount = 1.0`.
- Normal: mapa gerado em convenção OpenGL (Y+); no `CoronaNormal` é preciso `flipGreen = true` (testado contra bump).
- O piso de albedo precisa ser aplicado na luminância, não por canal (por canal clareia canais escuros e deixa madeira escura rosada).

## Limites
- A rugosidade é uma heurística a partir da luminosidade da foto (áreas escuras = mais rugosas), não gloss real.
- A altura só é usada como normal; o `_altura.png` fica disponível para deslocamento manual.
- Foto com perspectiva, reflexo ou sombra forte vira textura ruim mesmo com delight. Prefira fotos frontais, difusas, ≥ 1500 px.
- Imagens da internet têm direitos autorais: serve para visualização/estudo; para entregas, prefira fontes livres (ex.: ambientCG, Poly Haven).
- No modo `--periodo`, a foto precisa ser frontal; com perspectiva ou fotos de baixa resolução o tile sai macio (a média e a ampliação
  suavizam; a nitidez compensa em parte). O relevo vem só da luminosidade da foto: fios claros viram saliências.
- O `.ms` gerado nunca foi testado clicando no 3ds Max do usuário (só em batch); o diálogo `messageBox` final só aparece fora do modo silencioso.
