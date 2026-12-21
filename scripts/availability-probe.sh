#!/usr/bin/env bash
# Sends one request per 0.5 s to the frontend and logs HTTP status, version and serving pod.
# Used to prove the app stays available during pod failure and rolling updates.
# Usage: availability-probe.sh <url> <duration-seconds>
URL=${1:-http://$(minikube ip 2>/dev/null | grep -E '^[0-9.]+$' || echo 192.168.49.2):30080}; DURATION=${2:-120}
END=$(( $(date +%s) + DURATION )); ok=0; fail=0
while [ "$(date +%s)" -lt "$END" ]; do
  body=$(curl -s -m 3 -w '\n%{http_code}' "$URL/")
  code=$(echo "$body" | tail -1)
  ver=$(echo "$body" | grep -o 'id="app-version">[^<]*' | cut -d'>' -f2)
  pod=$(echo "$body" | grep -o 'id="pod-name">[^<]*' | cut -d'>' -f2)
  if [ "$code" = "200" ]; then ok=$((ok+1)); else fail=$((fail+1)); fi
  printf '%s  HTTP %s  version=%-12s pod=%s\n' "$(date +%T)" "$code" "$ver" "$pod"
  sleep 0.5
done
echo "SUMMARY: ${ok} successful, ${fail} failed requests ($(awk "BEGIN{printf \"%.2f\", 100*$ok/($ok+$fail)}")% availability)"
