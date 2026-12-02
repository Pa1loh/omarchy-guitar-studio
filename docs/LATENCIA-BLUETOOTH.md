# JBL: USB-C × Bluetooth e engenharia de baixa latência

Data: 2026-12-02 · v0.2.0 · kernel 7.2.15 · BlueZ 5.87 · PipeWire 1.6.9 · WirePlumber 0.5.18

> **Estado honesto:** durante o desenvolvimento a JBL estava **pareada mas desligada/desconectada** e o
> microfone Fifine **não estava conectado**. Portanto **ainda não há nenhuma medição acústica da JBL**.
> Tudo o que está marcado como "medido" abaixo foi medido no PipeWire real com dispositivos virtuais
> (sink nulo + microfone virtual com atraso conhecido), o que valida o método, não a caixa.

## 1. Seletor de conexão (USB-C / Bluetooth / Auto)

| Requisito | Implementação | Verificado |
| --- | --- | --- |
| Detecção automática | sink ALSA com `0ecb:214e` = USB-C; sink `bluez5` cujo endereço é o da JBL pareada = Bluetooth | unitário + grafo real |
| Auto | USB-C primeiro; Bluetooth como alternativa se `jbl_auto_bluetooth` = true (padrão) | grafo real (sinks virtuais) |
| Troca sem reiniciar o plugin | o supervisor recebe `SIGUSR2` + arquivo de comando; o fluxo de monitoramento **não é recriado** | grafo real |
| Encerramento da rota anterior | rampa até 0 → mudo → remoção de **todos** os links antigos → link novo | grafo real |
| Rampa suave | cosseno elevado de 600 ms na descida e na subida | grafo real |
| Sem rotas duplicadas | `link_nodes` ignora links existentes; antes de ligar remove links para outros sinks; após a troca verifica que o fluxo alimenta **exatamente um** sink, senão aborta | grafo real (sempre 2 links = L/R) |
| Confirmação do transporte | lido de volta dos links reais do PipeWire (`jbl status` → `active.linked_to`), com transporte e codec | grafo real |
| Reconexão | Auto: se o USB-C some, vai para o Bluetooth; quando volta, retorna ao USB-C. `jbl connect bluetooth` pede ao BlueZ para conectar a JBL já pareada | grafo real (failover) / ⏳ BlueZ |
| Persistência | `jbl_transport` em `config.json` | unitário |
| Saída global | **nunca** alterada | código |

Teste ponta a ponta (sinks virtuais `ogs.test.usb` e `ogs.test.bt` via gancho de teste `OGS_TEST_JBL_SINKS`):

```
start          -> usb  (2 links)
connect bt     -> bt   (2 links, 0 duplicados)  ~1,5 s incluindo rampa de descida+subida e partida do Python
connect auto   -> usb  (2 links)
USB removido   -> bt   (failover automático, rampa a partir de 0)
USB devolvido  -> usb  (retorno automático)
```

**Atenção (observado no seu sistema):** no WirePlumber a JBL Bluetooth é o *sink padrão configurado*.
Quando ela conecta, o **WirePlumber** (não este projeto) manda o áudio do sistema para ela. O volume
salvo pelo WirePlumber para essa rota é muito baixo; o projeto não lê nem altera esse valor.

## 2. Investigação Bluetooth

### Adaptador do notebook

| Item | Valor | Fonte |
| --- | --- | --- |
| Chipset | Intel AX211 (USB `8087:0033`), firmware `ibt-1040-0041` | `lsusb`, `dmesg` |
| Bluetooth core | versão 13 (= 5.4) | `btmgmt info` |
| CIS central/periférico (canais isócronos) | **suportado e ativo no controlador** | `btmgmt info` (`cis-central cis-peripheral`) |
| BlueZ | 5.87, sem `Experimental`/`KernelExperimental` em `main.conf` | `/etc/bluetooth/main.conf` |
| Endpoints de mídia registrados | **somente A2DP** (SBC, AAC, aptX, aptX HD/LL, LDAC, FastStream, Opus) — nenhum `BAP`/`LC3` | log do `bluetoothd` |
| `Media1.SupportedUUIDs` | só `110a`/`110b` (A2DP), sem PACS | D-Bus |
| Plugins de codec do PipeWire | inclui `lc3` (liblc3 1.1.3) | `/usr/lib/spa-0.2/bluez5` |

### Caixa

| Item | Valor | Fonte |
| --- | --- | --- |
| SoC | Actions ATS2875H | `~/bb4diag` (preservado) |
| Serviços anunciados (BR/EDR) | A2DP Sink, AVRCP, PnP, GATT, `0x6666` (não identificado), Fast Pair | `bluetoothctl info` |
| Serviços LE Audio (PACS/ASCS/BASS/CAS) | **nenhum** anunciado para este computador | `bluetoothctl info` |
| Especificação oficial | Bluetooth 5.4, A2DP 1.4, AVRCP 1.6, Auracast | site da JBL |
| LC3 / LE Audio | só mencionado por um review de terceiros (RTINGS), não pela ficha oficial | pesquisa |

### Conclusão sobre LC3

- LC3 é o codec do **LE Audio (BAP/CIS)**, não existe como codec A2DP comum. "LC3 na JBL" pode
  significar Auracast (broadcast entre caixas JBL) ou BAP unicast — **não comprovado** para esta unidade.
- O **hardware do notebook suporta CIS**, mas o **BlueZ não está com LE Audio habilitado**: isso exige
  `Experimental = true` e o UUID experimental do socket ISO (`6fbaf188-05e0-496a-9885-d6ddfdb4e03e`) em
  `/etc/bluetooth/main.conf` — configuração **global, de sistema, experimental**. Por requisito do
  projeto ela **não foi alterada**. Se você quiser testar: faça backup do `main.conf`, adicione as duas
  chaves, reinicie o `bluetooth.service`, re-pareie a caixa e rode `guitar-studio jbl codecs`; o
  diagnóstico mostra imediatamente se a JBL passou a anunciar PACS/ASCS.
- Mesmo com isso, a JBL hoje não anuncia serviços LE Audio. Logo **LC3 não é priorizado** — seria
  "forçar um codec incompatível". `guitar-studio jbl codecs` mostra os bloqueios em tempo real.

### Onde está a latência num enlace A2DP

| Etapa | Controlável daqui? | Como |
| --- | --- | --- |
| Quantum do grafo (o nosso fluxo) | sim, por fluxo | `node.latency` nos nós do plugin (perfis) |
| Buffer do sink bluez5 / tamanho de pacote do codec | parcial | escolha do codec entre os que a caixa ofereceu |
| Codificação (SBC ~ frames curtos; AAC tem atraso algorítmico maior) | escolha de codec | `jbl codecs <codec>` / `jbl optimize` |
| Retransmissões, intervalos, QoS do rádio | não no A2DP | só no BAP (presets QoS `bluez5.bap.*`, experimentais) |
| Buffer de jitter + DSP + amplificador da JBL | **não** | firmware fechado; só medível acusticamente |
| Reamostragem | evitada | tudo a 48 kHz; o PipeWire faz *adaptive resampling* entre relógios (USB/BT) |
| Ar até o microfone | física | ~2,9 ms por metro |

O PipeWire publica um parâmetro `Latency` nominal para o sink Bluetooth (vem do codec e do *delay
report* do AVDTP quando a caixa o envia). Ele é mostrado como **nominal**; o número que importa para
tocar é o **acústico** do Latency Lab.

## 3. Perfis de desempenho

| Perfil | Quantum por fluxo | Nominal | Codec BT |
| --- | --- | --- | --- |
| Ultra Low Latency | 64 | 1,33 ms | o mais rápido **medido** pelo Optimize (nunca adivinhado) |
| Performance | 128 | 2,67 ms | idem |
| Balanced (padrão) | 256 | 5,33 ms | não altera |
| High Quality | 512 | 10,67 ms | AAC, se a caixa oferecer |

Só `node.latency` dos nós do plugin muda. `clock.quantum`/`clock.min-quantum` globais **não** são
escritos. Trocar o codec usa `pactl set-card-profile` entre perfis A2DP que a própria caixa anunciou; o
perfil original é salvo em `~/.local/share/omarchy-guitar-studio/bt-codec-backup.json` antes da
primeira troca e volta com `jbl restore-defaults`.

### Medido no PipeWire real (dispositivos virtuais, microfone virtual com 37 ms de atraso)

3 execuções por quantum, 8 bursts cada:

| Quantum | Latência medida | Esperado (37 ms + 2 quanta do loopback virtual) | Jitter | Xruns do laboratório | CPU (busy) |
| --- | --- | --- | --- | --- | --- |
| 64 | 39,67 ms | 39,67 | 0–0,44 ms | **5 em 1 de 3 execuções** | 10–16 µs |
| 128 | 42,33 ms | 42,33 | 0 | 0 | 1–6 µs |
| 256 | 47,67 ms | 47,67 | 0 | 0 | 4–17 µs |
| 512 | 58,33 ms | 58,33 | 0 | 0 | 6–11 µs |

Leitura: o método acerta a latência ao centésimo de milissegundo, e **64 amostras já mostrou xruns**
neste notebook. 128 é o menor quantum estável aqui, mas isso precisa ser repetido com o Cube Baby e a JBL.

## 4. Bluetooth Latency Lab

- Sinal: chirps de 40 ms (300 Hz → 6 kHz) com janela de Hann, pico −10 dBFS, multiplicado pelo
  volume do fluxo (≤ teto de 20 %), espaçamento irregular de 0,48–0,56 s, silêncio antes e depois.
- Um único gravador (`ogs.lab.rec`) captura no **mesmo ciclo do grafo** a referência (saída do player)
  e o microfone → latência = atraso do burst entre os dois canais (filtro casado, pico sub-amostra).
- Mede: **saída do grafo → caixa → ar → microfone → grafo**. Inclui o caminho de captura do
  microfone (relatado como nominal, nunca subtraído "no chute").
- Estatísticas: média, mediana, P95, mín/máx, jitter (desvio padrão e P95−mediana), detecção (x de N),
  xruns dos nós (pw-top `ERR`), quantum real do grafo, codec, transporte.
- Ponta a ponta com o Cube Baby (`cube_e2e_estimate`, só quando o pedal está conectado): **estimativa** = latência nominal de captura do pedal + quantum do
  monitoramento + latência acústica medida (o DSP interno do pedal não entra). Medição acústica completa com a guitarra exige um segundo
  microfone/entrada e fica no roadmap.
- Exporta JSON (`ogs-latency/1`) em `~/.local/share/omarchy-guitar-studio/latency/`.
- Segurança: só toca com `--yes` (no painel, dois toques); aborta se o sink sumir; se os bursts param
  de ser ouvidos, marca `audio_lost_suspected`, registra `jbl.incident` e pede para **não repetir**.

## 5. Optimize Bluetooth

Para cada codec que a JBL ofereceu × quantum {64, 128, 256, 512}: 6 bursts. **Estável** = no máximo 1
burst perdido, 0 xruns no laboratório, jitter ≤ 3 ms e P95−mediana ≤ 6 ms. Vence a menor mediana
estável; resultado salvo em `bt_optimized` (usado pelos perfis Ultra/Performance).

Veredito (meta experimental < 20 ms, **sem garantia**):

| Mediana | Recomendação |
| --- | --- |
| < 20 ms | ok para tocar |
| 20–35 ms | marginal: USB-C recomendado para guitarra |
| > 35 ms | **USB-C para tocar; Bluetooth para backing tracks e música** |

Expectativa (não medida aqui): A2DP com SBC/AAC frequentemente fica acima de 100 ms em caixas portáteis,
porque o buffer de jitter da caixa domina. Se isso se confirmar na JBL, o produto recomenda USB-C.

## 6. Engenharia reversa: existe modo de baixa latência na JBL?

| Pergunta | Resposta | Base |
| --- | --- | --- |
| Gaming / low-latency mode | **Não encontrado** para a Boombox 4 na ficha oficial, no app documentado ou no protocolo público | JBL, openjbl, JBLProtocol4 (`~/bb4diag`) |
| Buffer oculto / parâmetros de DSP de latência | **Não documentados**. O Protocol 4 só tem EQ documentado para este modelo; `param.bin` (512 B) do OTA não foi decodificado | `~/bb4diag/docs/FINDINGS.md` |
| LE Audio específico | Auracast anunciado; BAP unicast não comprovado | ficha oficial / review |
| SDK Actions ATS2875H | não público; SDKs públicos de chips irmãos (ATS2853/ATS30xx) mostram volume sem rampa e nada sobre um modo de baixa latência exposto ao app | `~/bb4diag` |
| Firmware | AOTA criptografado/assinado; **não modificado** | `~/bb4diag` |

Nenhum comando proprietário foi enviado à caixa. Próximo passo seguro: capturar passivamente (HCI snoop
do Android) o app oficial e procurar um comando de latência — só observar, nunca reenviar.

## Fontes

- JBL Boombox 4 — especificações: https://global.jbl.com/BOOMBOX-4.html
- RTINGS review (menção a LE Audio/LC3): https://www.rtings.com/speaker/reviews/jbl/boombox-4
- BlueZ LE Audio (experimental + ISO socket): https://bluez.github.io/news/2022/le-audio-support/
- Collabora, LE Audio e Auracast no Linux (2025): https://www.collabora.com/news-and-blog/blog/2025/11/24/implementing-bluetooth-le-audio-and-auracast-on-linux-systems/
- `man pipewire-props` (bluez5.roles, bluez5.codecs, bluez5.bap.*)
