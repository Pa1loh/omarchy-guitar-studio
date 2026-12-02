#!/usr/bin/env bash
# Passive usbmon capture of the Cube Baby's bus. Read-only: it never sends anything to the pedal.
# Needs root for usbmon. Captures are written to reverse-engineering/captures/ (git-ignored).
set -euo pipefail
dir="$(cd "$(dirname "$0")" && pwd)/captures"; mkdir -p "$dir"
bus=$(for d in /sys/bus/usb/devices/*; do [[ -f $d/idVendor && $(cat $d/idVendor):$(cat $d/idProduct) == 301a:5555 ]] && cat $d/busnum; done | head -1)
[[ -n $bus ]] || { echo "Cube Baby (301a:5555) not connected" >&2; exit 1; }
sudo modprobe usbmon
out="$dir/cubebaby-$(date +%Y%m%d-%H%M%S).pcapng"
echo "Capturing usbmon$bus -> $out  (Ctrl+C to stop). Now move knobs / press footswitches one at a time."
sudo dumpcap -q -i "usbmon$bus" -w "$out" || true
sudo chown "$USER" "$out"
python3 "$(dirname "$0")/tools/decode_capture.py" "$out" | tee "${out%.pcapng}.jsonl"
