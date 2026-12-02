#!/usr/bin/env bash
# Idempotent installer for Omarchy Guitar Studio (user-level, no sudo, no system changes).
#   ./scripts/install.sh              install/update plugin + CLI, enable the bar widget
#   ./scripts/install.sh --hyprland   also source the optional Hyprland key bindings
#   ./scripts/install.sh --no-enable  install without enabling the bar widget
set -euo pipefail

ID="pa1loh.guitar-studio"
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DEST="$HOME/.config/omarchy/plugins/$ID"
BIN="$HOME/.local/bin/guitar-studio"
HYPR_SNIPPET="$HOME/.config/hypr/guitar-studio.conf"
ENABLE=1 HYPR=0

for a in "$@"; do
  case "$a" in
    --hyprland) HYPR=1 ;;
    --no-enable) ENABLE=0 ;;
    -h|--help) sed -n 2,6p "$0"; exit 0 ;;
    *) echo "unknown option: $a" >&2; exit 2 ;;
  esac
done

say() { printf '\033[1m==>\033[0m %s\n' "$*"; }

command -v python3 >/dev/null || { echo "python3 is required" >&2; exit 1; }
python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' || { echo "python >= 3.10 required" >&2; exit 1; }

say "Installing plugin into $DEST"
mkdir -p "$DEST"
# Copy only what the plugin needs; never symlinks (the Omarchy shell refuses them).
for item in manifest.json LICENSE README.md qml bin backend assets i18n; do
  [[ -e "$SRC/$item" ]] || continue
  rm -rf "${DEST:?}/$item"
  cp -rL "$SRC/$item" "$DEST/$item"
done
find "$DEST" -name '__pycache__' -type d -prune -exec rm -rf {} +
chmod +x "$DEST/bin/guitar-studio"

if command -v omarchy-plugin-validate >/dev/null; then
  omarchy-plugin-validate "$DEST"
fi

say "Installing CLI to $BIN"
mkdir -p "$(dirname "$BIN")"
cat > "$BIN" <<WRAP
#!/usr/bin/env bash
exec "$DEST/bin/guitar-studio" "\$@"
WRAP
chmod +x "$BIN"

if (( HYPR )); then
  say "Installing optional Hyprland bindings ($HYPR_SNIPPET)"
  cp "$SRC/scripts/hyprland-bindings.conf" "$HYPR_SNIPPET"
  line="source = $HYPR_SNIPPET"
  grep -qxF "$line" "$HOME/.config/hypr/hyprland.conf" 2>/dev/null || echo "$line" >> "$HOME/.config/hypr/hyprland.conf"
fi

command -v omarchy-shell >/dev/null && omarchy-shell -q shell rescanPlugins >/dev/null 2>&1 || true

if (( ENABLE )) && command -v omarchy-plugin-enable >/dev/null; then
  if omarchy-plugin-list 2>/dev/null | grep -q "$ID.*enabled"; then
    say "Bar widget already enabled"
  else
    say "Enabling bar widget"
    omarchy-plugin-enable "$ID" --section right || true
  fi
fi

command -v omarchy-restart-shell >/dev/null && { say "Reloading Omarchy shell"; omarchy-restart-shell >/dev/null 2>&1 || true; }

say "Done. Try: guitar-studio doctor"
case ":$PATH:" in *":$HOME/.local/bin:"*) ;; *) echo "note: add ~/.local/bin to PATH";; esac
