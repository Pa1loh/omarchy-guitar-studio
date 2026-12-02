# Roadmap

## v0.3.0 — Product design ✅ código · ⏳ aprovação visual
- [x] Quick Panel na barra + janela Studio nativa (6 telas) · [x] design system em `qml/components/`
- [x] Modo demo rotulado · [x] testes QML no CI · [x] PANIC cancela todos os jobs
- [x] Cube Baby real: identificação, leitura dos presets, backup (live RAM é só escrita → estado estimado)
- [ ] Aprovação visual do proprietário (#18)
- [ ] Edição ao vivo audível (fones) · captura de knobs/footswitches (#1–#6)
- [ ] Medição acústica da JBL com o Fifine (#11) · bateria/EQ/energia só com comando comprovado (#24)

## P0 — MVP (v0.1.0) ✅ código · ⏳ validação no hardware
- [x] Detecção e identificação de variante (Guitar/AC) · [x] protocolo validado contra vetores e capturas de terceiros
- [x] Backup das regiões acessíveis · [x] comunicação MIDI (rawmidi) · [x] roteamento de áudio seguro
- [x] Plugin nativo Omarchy · [x] instalação local · [x] publicação
- [ ] **Validar tudo no Cube Baby e na JBL do mantenedor** (ver MATRIZ-DE-TESTES)

## P1
- [x] Editor ao vivo, biblioteca, IRs, JBL (leitura), afinador, gravação
- [ ] Rotular os 9 TYPEs ouvindo · [ ] calibrar TIME do delay em ms
- [ ] IR: conversão para fase mínima antes de truncar

## P2
- [x] FX Linux nativos · [x] AI Tone Studio local · [x] backing tracks · [x] setlists
- [ ] LV2 (compressor, chorus, pitch) e Neural Amp Modeler quando instalados
- [ ] Looper

## P3
- [ ] Captura de footswitches/knobs (se o pedal os anunciar)
- [ ] Footswitch → ações do Linux (looper, gravação, backing)
- [ ] Identificação do SoC pela placa (fotos) antes de qualquer estudo de firmware
