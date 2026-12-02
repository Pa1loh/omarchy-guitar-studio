# Smart Home e automação

Nenhuma ferramenta de automação é dependência obrigatória.

## Cena Guitar Mode

```bash
guitar-studio scene guitar-mode                       # detecta pedal/JBL, não toca nada
guitar-studio scene guitar-mode --tone numb-solo --open-panel
guitar-studio scene guitar-mode --start               # opt-in: inicia monitoramento (mudo + rampa)
```

## Hyprland

`./scripts/install.sh --hyprland` instala `scripts/hyprland-bindings.conf`:
`SUPER CTRL ALT G` painel · `SUPER CTRL ALT J` liga/desliga monitoramento ·
`SUPER CTRL ALT SHIFT G` pânico. IPC: `omarchy-shell pa1loh.guitar-studio open|toggle|panic|showTab N`.

## systemd de usuário (opcional)

```ini
# ~/.config/systemd/user/guitar-mode.service
[Unit]
Description=Guitar Studio - Guitar Mode scene (no audio)
[Service]
Type=oneshot
ExecStart=%h/.local/bin/guitar-studio scene guitar-mode
```

## MQTT / Home Assistant / Music Assistant

`guitar-studio config mqtt '{"enabled": true, "host": "homeassistant.local", "topic": "omarchy/guitar-studio"}'`
publica o resultado da cena via `mosquitto_pub` (se instalado). No Home Assistant, um `mqtt` trigger
nesse tópico pode, por exemplo, acender a luz do estúdio. Para o sentido inverso, um
`shell_command`/SSH pode chamar `guitar-studio scene guitar-mode`. Integração com Music Assistant:
planejada (backing tracks via MPRIS já funcionam com `automation run --mpris`).
