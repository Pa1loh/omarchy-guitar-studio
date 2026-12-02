#!/usr/bin/env bash
# Removes the plugin and CLI. Your tones, backups and recordings are kept unless --purge.
set -euo pipefail
ID="pa1loh.guitar-studio"
PURGE=0
[[ ${1:-} == --purge ]] && PURGE=1

"$HOME/.local/bin/guitar-studio" panic >/dev/null 2>&1 || true
command -v omarchy-plugin-disable >/dev/null && omarchy-plugin-disable "$ID" >/dev/null 2>&1 || true
rm -rf "$HOME/.config/omarchy/plugins/$ID"
rm -f "$HOME/.local/bin/guitar-studio"
if [[ -f $HOME/.config/hypr/hyprland.conf ]]; then
  sed -i "\|^source = $HOME/.config/hypr/guitar-studio.conf$|d" "$HOME/.config/hypr/hyprland.conf"
fi
rm -f "$HOME/.config/hypr/guitar-studio.conf"
if (( PURGE )); then
  rm -rf "$HOME/.local/share/omarchy-guitar-studio" "$HOME/.config/omarchy-guitar-studio" "$HOME/.local/state/omarchy-guitar-studio"
  echo "Removed plugin, CLI and all data (recordings in ~/Music/GuitarStudio are kept)."
else
  echo "Removed plugin and CLI. Data kept in ~/.local/share/omarchy-guitar-studio (use --purge to remove)."
fi
command -v omarchy-restart-shell >/dev/null && omarchy-restart-shell >/dev/null 2>&1 || true
