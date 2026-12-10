#!/bin/sh
set -eu

BASE_URL="${BASE_URL:-http://localhost:8080}"

request() {
    label="$1"
    expected="$2"
    shift 2
    code=$(curl -sS -o /tmp/qr-api-response.json -w '%{http_code}' "$@")
    if [ "$code" != "$expected" ]; then
        echo "FAIL $label: HTTP $code attendu $expected"
        cat /tmp/qr-api-response.json
        exit 1
    fi
    echo "PASS $label"
}

request "IHM accessible" "200" "$BASE_URL/"
request "commande inconnue" "404" "$BASE_URL/api/inconnue"
request "EAN13 invalide" "400" -X POST "$BASE_URL/api/codes" \
  -H 'Content-Type: application/json' \
  -d '{"type":"Code-barres","value":"4006381333932"}'
code=$(curl -sS -o /tmp/qr-api-response.json -w '%{http_code}' -X POST "$BASE_URL/api/codes" \
  -H 'Content-Type: application/json' \
  -d '{"type":"Code-barres","value":"4006381333931"}')
if [ "$code" != "200" ] && [ "$code" != "201" ]; then
    echo "FAIL EAN13 valide créé ou connu: HTTP $code"
    cat /tmp/qr-api-response.json
    exit 1
fi
echo "PASS EAN13 valide créé ou connu"
request "EAN13 déjà connu" "200" -X POST "$BASE_URL/api/codes" \
  -H 'Content-Type: application/json' \
  -d '{"type":"Code-barres","value":"4006381333931"}'
request "liste paginée" "200" "$BASE_URL/api/codes?page=1&taillePage=20"
request "valeur trop longue" "400" "$BASE_URL/api/codes?valeur=$(printf 'x%.0s' $(seq 1 2001))"
request "image invalide" "400" -X POST "$BASE_URL/api/decode" \
  -H 'Content-Type: application/json' \
  -d '{"image":"not-base64"}'
