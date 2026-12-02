# Firmware — possibilidades reais de expansão

Investigação **offline e não destrutiva**. Nenhum flash, downgrade, escrita arbitrária de memória,
fuzzing ou comando desconhecido foi executado em hardware.

## O que se sabe

| Item | Achado | Evidência |
| --- | --- | --- |
| Memória | flash de 512 KiB no banco 0, setor de 4 KiB, **firmware e IRs na mesma flash** | terceiros (Ghidra do CubeSuite) |
| Layout | info de flash traz `0x30000` e `0x60000` (provável limite de regiões) e IR em `0x69000–0x70FFF` | terceiros; significado dos dois primeiros **inferido** |
| Atualização | CubeSuite inclui `cubebaby_A_20220706.up` (para o Cube Baby **não-AC**) e busca listas de firmware por **HTTP sem criptografia** | terceiros |
| Formato `.up` | não analisado publicamente | — |
| Chipset / SDK | **não identificado**; sem SDK, datasheet ou documentação pública | — |
| Comandos de escrita | `0x21` apaga setor e `0x22` escreve em qualquer endereço do banco 0 — ou seja, existe caminho de regravação da flash pelo USB, **sem recuperação conhecida** se falhar | terceiros |

## Avaliação

| Ideia | Viável? | Por quê |
| --- | --- | --- |
| Ampliar efeitos internos | **Não, hoje.** | Sem identificar o DSP e o formato do firmware não há como compilar ou injetar algoritmos. O DSP do notebook (PipeWire) já cobre essa necessidade com latência de ~5 ms. |
| Alterar footswitches | **Não, hoje.** | Exige modificar firmware. Alternativa sem risco: se os footswitches gerarem qualquer evento USB observável, mapeá-los no Linux (a investigar com `midi monitor`). |
| Novas funções MIDI | **Não, hoje.** | Idem. O Linux pode traduzir MIDI de outro controlador para escritas ao vivo documentadas. |
| Novos modos de áudio | **Não.** | Descritores USB vêm do firmware. |
| Bluetooth A2DP source | **Não.** | Nenhuma interface Bluetooth é anunciada ou documentada para o Cube Baby; não há evidência de rádio. |
| USB host / OTG | **Não.** | O pedal é dispositivo USB; nada indica controlador host. |
| Enviar áudio direto à JBL | **Não sem o notebook** (ou outro host USB). O caminho suportado é Cube Baby → notebook → JBL. |
| Firmware personalizado | **Tecnicamente concebível, não recomendado.** | Requer: identificar o SoC (abrir o pedal), obter um dump (o próprio comando de leitura alcançaria a flash, mas este projeto bloqueia essa região por política), engenharia reversa do binário e um método de recuperação (SWD/JTAG). Sem recuperação, um erro inutiliza o pedal. |

## Recomendação

Tratar o Cube Baby como um front-end analógico/DSP fechado e estender **no Linux**: efeitos via
filter-chain/LV2, automação, tone library. Se um dia houver interesse real em firmware, o primeiro
passo seguro é **identificar o chip pela placa** (fotos dos CIs) — nenhum comando USB é necessário
para isso.

## JBL Boombox 4

Ver `~/bb4diag/docs/FINDINGS.md` (preservado): SoC Actions ATS2875H, imagens AOTA criptografadas
(entropia 8,0 bits/byte) e provavelmente assinadas. Modificar o firmware da JBL está **fora do
escopo** por requisito do projeto.
