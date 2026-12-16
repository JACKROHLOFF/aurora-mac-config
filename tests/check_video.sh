#!/usr/bin/env bash
# Local synthetic clip only. Require hardware frames so fallback cannot pass.
set -euo pipefail
ffmpeg=${FFMPEG:-ffmpeg}
device=${VAAPI_DEVICE:-/dev/dri/renderD128}
dir=$(mktemp -d)
trap 'rm -rf -- "$dir"' EXIT
"$ffmpeg" -v error -f lavfi -i testsrc2=size=1280x720:rate=30 \
  -frames:v 60 -pix_fmt yuv420p -c:v libx264 -preset veryfast "$dir/test.mp4"
"$ffmpeg" -v error -i "$dir/test.mp4" -vf format=nv12 -f framemd5 "$dir/software"
"$ffmpeg" -v error -hwaccel vaapi -hwaccel_device "$device" -hwaccel_output_format vaapi \
  -i "$dir/test.mp4" -vf 'hwdownload,format=nv12' -f framemd5 "$dir/hardware"
test "$(grep -c '^0,' "$dir/hardware")" -eq 60
cmp "$dir/hardware" "$dir/software"
echo "All 60 H.264 frames match the software decoder."
