# Matriz de testes e funcionalidades

Data: 2026-12-02 · v0.3.0 · Omarchy 4.5.0 · PipeWire 1.6.9 · WirePlumber 0.5.18 · Quickshell 0.3.2 · Python 3.14

**Hardware durante o desenvolvimento:** o Cube Baby e a JBL Boombox 4 **não estavam conectados** ao
USB. Por isso nenhuma linha abaixo diz "testado no pedal real" ainda. Testes de áudio foram feitos no
PipeWire real com o microfone do notebook ligado a um **sink nulo** criado para o teste (inaudível).

Legenda: ✅ passou · ⏳ pendente (precisa do hardware/você) · 🧪 experimental · ❌ não suportado

## Automatizados (CI, hardware simulado) — `python3 -m unittest` → 52/52 ✅

Protocolo (vetor do cuvave-midi, ida e volta de todos os comandos, chip id da captura real do Guitar,
checksum inválido), pedal (variante, presets, escrita ao vivo volátil e limitada, confirmação para
escrita persistente, **firmware inalcançável sem enviar nenhum byte**, offsets proibidos, IR,
loopback, variante desconhecida só leitura), motor de timbres (6 músicas pedidas, faixas válidas nas
duas variantes, TYPE intocado sem rótulos), biblioteca/bundles, timeline, filter-chain (só cortes,
IR de reverb com norma L1 ≤ 1), parser MIDI, afinador (E2/A2/G3/E4 ±1 %), medidor, CLI JSON.

## Matriz

| Funcionalidade | Implementada | Testada no sistema real | Testada no hardware real | Estado |
| --- | --- | --- | --- | --- |
| Detecção do Cube Baby (sysfs) | sim | sim (ausência tratada) | ✅ 301a:5555 | — |
| Variante pelo chip id | sim | simulador | ✅ `0x4F06` = Guitar | — |
| Comunicação MIDI (rawmidi) | sim | — | ✅ identify/status/leituras; respostas perdidas ocasionais → 2 novas tentativas só em leituras | — |
| Leitura de presets | sim | simulador | ✅ salvos A/B/C; **RAM ao vivo lê zeros** (somente escrita) | estado ao vivo = estimativa |
| Edição volátil ao vivo | sim | simulador | ✅ ACK do pedal (escrita do mesmo valor salvo); ⏳ efeito audível com você | — |
| Salvar presets (backup + `--yes` + verificação) | sim | simulador | ✅ recusa sem edições (não grava zeros); ⏳ gravação real com você | corrigido na 0.3.0 |
| Backup completo (presets + IRs) | sim | simulador | ✅ 20,7 s, 3 novas tentativas de leitura | — |
| IR export/import (dry run, backup, verificação) | sim | simulador | ⏳ | — |
| USB loopback | sim | simulador | ⏳ | — |
| Bypass (aproximação de DI) | sim | simulador | ⏳ | 🧪 |
| Seleção do preset ativo por USB | não | — | — | ❌ sem comando documentado |
| Eventos de footswitch/knob | monitor passivo | — | ⏳ | 🧪 |
| Detecção da JBL (USB/BT) | sim | sim (ausente; pareada não conectada) | ⏳ | — |
| Bateria da JBL | via BlueZ | sim (sem valor exposto) | ⏳ | — |
| EQ/energia da JBL | não | — | — | ❌ |
| Roteamento de monitoramento | sim | ✅ mic → sink nulo | ⏳ | — |
| Início em mudo + links após mudo | sim | ✅ | ⏳ | — |
| Rampas de volume | sim | ✅ | ⏳ | — |
| Teto de 20 % | sim | ✅ (pedido 50/80 → 0,2) | ⏳ | — |
| Pânico | sim | ✅ 0,22 s | ⏳ | — |
| Hotplug / reconexão sem fallback | sim | ✅ (sink removido e recriado) | ⏳ | — |
| Latência solicitada vs medida | sim | ✅ 256 → quantum 256 @ 48 kHz = 5,33 ms | ⏳ | — |
| Medidor / clipping | sim | ✅ (mic interno a +30 dB marcou clip) | ⏳ | — |
| Afinador | sim | unitário | ⏳ | — |
| FX Linux (gate/drive/EQ/delay/reverb) | sim | ✅ carregado e rodando, 125 µs/ciclo | ⏳ escuta | — |
| Cab IR no Linux | sim | unitário (render) | ⏳ | — |
| Compressor / chorus / pitch / NAM | detecção de LV2 | — | — | ❌ sem LV2 instalado |
| Looper | não | — | — | ❌ (roadmap) |
| Gravação WAV/FLAC | sim | — | ⏳ | — |
| Backing tracks / metrônomo | sim | — | ⏳ | — |
| Automação por timestamp | sim | unitário | ⏳ | — |
| AI Tone Studio | sim | ✅ CLI | ⏳ escuta | aproximação |
| Plugin QML carrega no Omarchy (v0.3 Quick Panel + janela Studio) | sim | ✅ sem erros no log do shell; 6 telas capturadas em 1320×860 e 980×640 | ✅ pedal real exibido (estado estimado) | — |
| Modo demo (studio/offline/error/lab) | sim | ✅ capturas rotuladas "DEMO DATA" | — | dados ilustrativos, não medições |
| Testes de interação QML (qmltestrunner) e lógica (node) | sim | ✅ 10 + 9 testes, CI | — | — |
| Navegação por teclado | sim | ✅ testes de componente (knob, botões, segmented); atalhos Ctrl+1…6 | ⏳ uso diário | — |
| Cores do tema (Omarchy e Studio roxo) | sim | ✅ (screenshots) | — | trocar tema do Omarchy em tempo real ⏳ |
| `ui-state` com PipeWire indisponível | sim | ✅ unitário: degrada por seção | — | — |
| Instalação idempotente / desinstalação | sim | ✅ instalado 4× | — | — |
| CPU/RAM | — | 125 µs DSP; supervisor Python ocioso em sleep | — | — |
| Seletor USB-C / Bluetooth / Auto | sim | ✅ sinks virtuais: troca, 0 duplicados, failover e retorno | ⏳ | — |
| Persistência da preferência | sim | ✅ unitário | — | — |
| Conexão Bluetooth pelo BlueZ (`jbl connect bluetooth`) | sim | — | ⏳ caixa desligada | — |
| Codecs negociados / troca de codec | sim | parcial (lista de plugins) | ⏳ | — |
| LE Audio / LC3 | diagnóstico | ✅ bloqueado: BlueZ sem BAP, caixa sem PACS/ASCS | — | ❌ hoje |
| Perfis 64/128/256/512 | sim | ✅ quantum real = pedido; 64 teve xruns (1 de 3) | ⏳ | — |
| Latency Lab (método) | sim | ✅ microfone virtual 37 ms: erro < 0,01 ms | ⏳ Fifine + JBL | — |
| Latência acústica USB-C | sim | — | ⏳ | — |
| Latência acústica Bluetooth | sim | — | ⏳ | — |
| Optimize Bluetooth | sim | regra de estabilidade unitária | ⏳ | — |
| Estimativa ponta a ponta com Cube Baby | sim | — | ⏳ | estimativa |

## Roteiro de validação com hardware (com você)

1. Conectar o Cube Baby: `guitar-studio doctor` e `guitar-studio pedal info`.
2. `guitar-studio pedal backup` (sem escrita).
3. **Fones de ouvido**, não a JBL: `guitar-studio start --output <fone>` com volume 10.
4. `guitar-studio pedal set gain=2` e conferir que o som muda; `tone undo`.
5. Só depois, a JBL em modo USB: `guitar-studio start` (vai a 15 % com rampa). Qualquer anomalia:
   `p` / `guitar-studio panic` e registrar.
6. Latency Lab: Fifine a ~50 cm da caixa, `guitar-studio jbl latency --measure --yes --target usb`,
   depois `--target bluetooth`; `guitar-studio jbl optimize --yes` só se o Bluetooth se mostrar estável.
