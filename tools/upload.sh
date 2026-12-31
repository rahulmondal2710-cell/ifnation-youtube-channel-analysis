#!/usr/bin/env bash
# Send a video to an open YouTube resumable upload, continuing after a dropped connection.
# usage: tools/upload.sh video.mp4 file-with-upload-link
set -u
F=$1; U=$(tr -d '\n' < "$2"); N=$(stat -c %s "$F"); OUT=$(mktemp); HDR=$(mktemp)
trap 'rm -f "$OUT" "$HDR"' EXIT
for try in 1 2 3 4 5 6; do
  code=$(curl -s -o "$OUT" -D "$HDR" -w '%{http_code}' -X PUT -H "Content-Range: bytes */$N" -H 'Content-Length: 0' "$U")
  case $code in
    200|201) cat "$OUT"; exit 0;;
    308) r=$(tr -d '\r' < "$HDR" | sed -n 's/^[Rr]ange: bytes=0-//p'); start=$(( ${r:--1} + 1 ));;
    4*) echo "upload link refused: $code"; cat "$OUT"; exit 1;;
    *) sleep $((try*3)); continue;;
  esac
  echo "sending from byte $start of $N" >&2
  code=$(tail -c +$((start+1)) "$F" | curl -s -o "$OUT" -w '%{http_code}' -X PUT -H 'Content-Type: video/mp4' \
    -H "Content-Length: $((N-start))" -H "Content-Range: bytes $start-$((N-1))/$N" -H 'Expect:' -T - "$U")
  case $code in 200|201) cat "$OUT"; exit 0;; esac
  echo "stopped with $code, trying again" >&2; sleep $((try*3))
done
exit 1
