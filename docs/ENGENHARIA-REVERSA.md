# Relatório de engenharia reversa — Cube Baby

Data: 2026-12-01 · Versão do projeto: 0.1.0

## Resumo

O protocolo do Cube Baby já foi decifrado de forma independente por quatro projetos abertos. Este
trabalho **cruzou** as quatro fontes, resolveu divergências, identificou como distinguir as variantes
e reimplementou o protocolo com uma fronteira de segurança rígida. A validação no pedal do
mantenedor ainda está **pendente** (o pedal não estava conectado durante o desenvolvimento).

## Fontes estudadas

| Projeto | Licença | Variante | Método | O que contribuiu |
| --- | --- | --- | --- | --- |
| pferreir/cuvave-midi | GPL-3.0 | Guitar | captura USB + leitura do código | framing, empacotamento 7 bits, checksum, mapa de memória inicial, vetor de teste |
| walbertfreitas/cubebaby-editor | MIT | AC | captura em Wine + Ghidra do CubeSuite 2.8.10 | comandos, tabela de chip ids e blocos, mapa do AC, formato de IR, presets de fábrica, trava de flash |
| MrGariZack/cubecontrol | MIT | Guitar | 38 experimentos com hardware real, fixtures de captura | faixas máximas reais, espelho da RAM ao vivo, MOD bipolar, offsets por slot |
| wkonda/CubeSuite (Android) | GPL-3.0 | Guitar | app funcional | nomes dos módulos (AMP/CAB/MOD) e faixas |

Nenhum código foi copiado; os fatos (formatos, endereços, faixas) são reimplementados e creditados.

## Descobertas próprias deste trabalho

1. **Identificação de variante.** Guitar e AC usam o **mesmo VID:PID** `301a:5555`, então qualquer
   ferramenta que identifica pelo USB pode escrever o mapa errado no pedal. A variante é dada pelo
   chip id em banco 0 `0x2100`+4. Decodifiquei a captura real `003-cubesuite-startup` do cubecontrol:
   **Cube Baby Guitar = `0x4F06`**; o cubebaby-editor documenta **AC = `0x4FCE`**. Ambos têm base de
   IR em `0x69000` e bloco de 128 bytes. Variante desconhecida → somente leitura. *(terceiros)*
2. **Divergência de nomes resolvida.** cuvave-midi chama os bytes 10–12 de IR/Delay/Tone section;
   CubeSuite chama de CAB_SW/MOD_SW/AMP_SW. Os módulos batem (10=CAB/IR, 11=MOD/delay, 12=AMP/tone).
3. **Reverb pertence ao módulo CAB** no Guitar (CubeSuite), embora a UI de outros projetos o coloque
   junto do delay.
4. **Bypass próximo de DI**: desligar as três seções por escrita ao vivo documentada
   (`pedal bypass`). Se o caminho USB fica realmente sem processamento é **experimental** — depende
   de medição.

## Respostas aos itens investigados

| Item | Situação |
| --- | --- |
| Chipset principal / DSP | **Desconhecido.** O identify responde "SINCO-CubeBaby"; o USB se apresenta como "SmartlinkTechnology". Nenhuma fonte identifica o SoC. Requer abertura do pedal (não feito). |
| Versão de firmware | AC reporta `V0.0.1` (terceiros). O byte de versão em `0x2100` vale 1. Para o Guitar: será lido do pedal real. |
| Descritores / interfaces / endpoints | UAC + USB-MIDI class-compliant (terceiros). `guitar-studio devices --json` lista interfaces, endpoints e drivers via sysfs quando conectado. |
| Protocolo SysEx | Documentado em [PROTOCOLO.md](PROTOCOLO.md). |
| Estrutura dos presets | 3 × 16 bytes, ver [MAPA-DE-PARAMETROS.md](MAPA-DE-PARAMETROS.md). |
| RAM / persistente | RAM ao vivo = banco 5 com bit `0x80000000`; persistente = banco 5 sem o bit; flash = banco 0. |
| Armazenamento de IRs | 8 setores de 4 KiB a partir de `0x69000`, 512 floats a 48 kHz. |
| Footswitches / potenciômetros | **Não observados por MIDI** em nenhuma fonte. Hipótese: o pedal não os anuncia. Teste preparado: `midi monitor` + `reverse-engineering/capture.sh` com sua participação. |
| Rotas internas de áudio | Captura USB 1 canal (pós-efeitos, segundo terceiros). Loopback `0x3000` controla retorno do áudio USB. |
| Guitarra limpa (DI) | **Não há DI documentado.** Alternativa: `pedal bypass` (experimental). |
| Modos USB e loopback | Loopback on/off implementado e documentado. |
| Recursos ocultos | Bytes 13–15 dos presets (sempre 0), status de 6 bytes, comando `0x50` de outros modelos: **não explorados** por política (nada de comandos desconhecidos no hardware). |

## Metodologia segura adotada

- Só comandos e endereços documentados por pelo menos uma fonte com hardware real.
- Lista branca no código (`backend/guitar_studio/cubebaby/pedal.py`): leituras e escritas fora das
  regiões documentadas são recusadas **antes** de qualquer byte sair; testado em `tests/test_pedal.py`.
- Nada de fuzzing, varredura de memória, flash ou downgrade.
- Histórico de cada quadro TX/RX em `~/.local/state/omarchy-guitar-studio/midi-history.jsonl`.

## Próximas capturas (precisam do pedal e de você)

1. `guitar-studio pedal info --json` → confirmar chip id, versão e variante.
2. `guitar-studio pedal backup` → backup inicial completo (presets + 8 IRs).
3. `guitar-studio midi monitor` enquanto você gira cada knob e pisa no footswitch, um de cada vez.
4. `guitar-studio pedal set` em cada parâmetro, ouvindo pelo fone, para rotular os 9 TYPEs.
5. Ler o status (`0x12`) com o seletor em A, B e C para ver se ele informa o preset ativo.
