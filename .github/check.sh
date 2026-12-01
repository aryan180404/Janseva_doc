#!/usr/bin/env bash
# Uses the running app through port 3000 only, under an address that is not localhost.
set -euo pipefail
PORT="${PORT:-3000}"
site="http://127.0.0.1:$PORT"
visitor=(-sS --fail-with-body --max-time 60 -H "Host: visitor.example:$PORT")

echo "main screen"
grep -q "<title>JanSeva AI" <<< "$(curl "${visitor[@]}" "$site/")"
echo "API"
grep -q '"provider":"rules"' <<< "$(curl "${visitor[@]}" "$site/api/health")"
grep -q ration_card <<< "$(curl "${visitor[@]}" "$site/api/services")"

echo "the list of everything stays closed"
for path in /api/applications /api/docs /api/openapi.json; do
  test "$(curl -s -o /dev/null -w '%{http_code}' -H "Host: visitor.example" "$site$path")" = 404
done

for language in en hi mr; do
  echo "an application in $language, to its PDF"
  json=(-H "Content-Type: application/json")
  id=$(curl "${visitor[@]}" "${json[@]}" "$site/api/application/create" \
    -d "{\"service_id\":\"ration_card\",\"language\":\"$language\",\"consent\":true}" | grep -oE -m 1 '"id":"JS-[0-9a-f]{16}' | grep -oE 'JS-[0-9a-f]{16}')
  curl "${visitor[@]}" "${json[@]}" "$site/api/ai/next-question" -o /dev/null \
    -d "{\"application_id\":\"$id\",\"text\":\"My name is Aryan Sharma\",\"channel\":\"text\"}"
  curl "${visitor[@]}" "${json[@]}" -X PATCH "$site/api/application/$id/fields" -o /dev/null -d '{"fields":{
    "full_name":"Aryan Sharma","date_of_birth":"1998-08-15","address":"Pune","pincode":"411001","mobile":"9876543210",
    "annual_family_income":"240000","family_members_count":"3","family_member_names":"Sita, Ram"}}'
  for sample in residence_matching photograph_sample; do
    curl "${visitor[@]}" "${json[@]}" "$site/api/documents/sample" -o /dev/null \
      -d "{\"application_id\":\"$id\",\"sample_id\":\"$sample\"}"
  done
  # Larger than 4 MB, smaller than the 10 MB limit.
  { printf '%%PDF-1.4\n'; head -c 8000000 /dev/zero; } > "${TMPDIR:-/tmp}/large.pdf"
  curl "${visitor[@]}" "$site/api/documents/upload" -o /dev/null -F "application_id=$id" \
    -F document_type=residence_proof -F "file=@${TMPDIR:-/tmp}/large.pdf;type=application/pdf"
  curl "${visitor[@]}" -X POST "$site/api/application/$id/confirm" -o /dev/null
  for _ in 1 2; do curl "${visitor[@]}" -X POST "$site/api/application/$id/generate-pdf" -o /dev/null; done
  curl "${visitor[@]}" "$site/api/application/$id/pdf" -o "${TMPDIR:-/tmp}/copy.pdf"
  test "$(head -c 5 "${TMPDIR:-/tmp}/copy.pdf")" = "%PDF-"
done
echo "all good"
