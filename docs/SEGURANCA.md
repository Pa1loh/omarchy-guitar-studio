# Segurança

## Áudio (modo seguro da JBL)

| Regra | Implementação | Verificado |
| --- | --- | --- |
| Nada toca sozinho | monitoramento, backing e metrônomo só começam por comando explícito; a cena Guitar Mode só inicia áudio com `--start` | código + testes |
| Início em mudo | o fluxo é criado com `node.autoconnect=false`, recebe `mute=true` e volume 0, **só então** é ligado ao sink | medido no PipeWire (sink nulo) |
| Rampas | cosseno elevado de 600 ms (`ramp_ms`) em toda mudança de volume, início e parada | medido |
| Teto de 20 % | `volume_cap` = 20; pedir mais é limitado; subir o teto exige `--yes` | testes + medido (`channelVolumes` = 0.2) |
| Botão de emergência | `guitar-studio panic`, tecla `p` no painel, atalho opcional `SUPER CTRL ALT SHIFT G`; muta e derruba o fluxo, backing e metrônomo | medido: 0,22 s |
| Sem fallback perigoso | captura com `node.dont-fallback/dont-reconnect/dont-move`: tirar o pedal nunca liga o microfone do notebook na caixa | medido (hotplug) |
| Hotplug | dispositivo sumiu → fluxo derrubado em silêncio; voltou → religado do zero com rampa | medido |
| Saída global | nunca alterada; a JBL é alvo do próprio fluxo, não o sink padrão | código |
| Efeitos Linux | todo estágio com ganho ≤ 1 (EQ só corta; reverb com IR de norma L1 = 1); drive é cortado em ±0,5; clamp final em ±1; volume aplicado **depois** dos efeitos | testes |
| Volume do pedal | aplicar um timbre **preserva** o VOLUME atual do pedal, salvo `--with-volume` | código |

| Troca USB-C/Bluetooth | rampa até 0, mudo, remove todos os links antigos, liga o novo, verifica que há **um** destino só, sobe em rampa | medido (sinks virtuais) |
| Latency Lab | só com `--yes` (painel: dois toques); chirps de 40 ms com janela de Hann a −10 dBFS × volume ≤ teto; aborta se a saída sumir; perda de áudio → `jbl.incident` e "não repita"; `panic` também mata o laboratório | testes + código |
| Codec Bluetooth | só entre os que a caixa anunciou; perfil original salvo antes; `jbl restore-defaults` | código |
| Configuração global | `clock.quantum`, `main.conf` do BlueZ e configs do WirePlumber **não** são escritos | código |

O limite de software **não** é proteção física. Para desenvolvimento e sessões longas use fones ou
outra caixa (`guitar-studio route output <sink>`).

Proibido por projeto: reproduzir deliberadamente o defeito, testes de estresse, alterar firmware,
desativar proteções.

## Pedal

- Lista branca de endereços no código; região de firmware inalcançável (testado).
- Escritas persistentes (presets, IRs) exigem `--yes` e fazem backup **antes**.
- Importação de IR faz *dry run* por padrão; gravação faz backup das 8 IRs e verifica por leitura.
- Variante desconhecida → somente leitura.
- O painel Dev Tools é somente leitura; não há escrita arbitrária de memória em nenhuma interface.

## Privacidade

Sem telemetria, sem rede. Diagnósticos não incluem números de série nem MACs. Capturas USB ficam em
`reverse-engineering/captures/` (ignorado pelo git).
