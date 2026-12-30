#!/usr/bin/env sh
set -eu

if [ "${SPAR_DEMO_AUTOSYNC:-true}" != "true" ]; then
  echo "[spar-demo-autosync] SPAR_DEMO_AUTOSYNC=${SPAR_DEMO_AUTOSYNC:-false}; exiting."
  exit 0
fi

BANK_CODE="${SPAR_BANK_CODE:-EXAMPLE-BANK}"
BRANCH_CODE="${SPAR_BRANCH_CODE:-MAIN}"
INTERVAL="${SPAR_DEMO_AUTOSYNC_INTERVAL:-60}"
DSN="${REGISTRY_RO_DSN:-postgresql://pbms_reader:admin@host.docker.internal:5535/refugee_registry_db}"
SPAR_USER="${SPAR_DB_USER:-sparuser}"
SPAR_DB="${SPAR_DB_NAME:-spardb}"
FIXTURE_CSV="/fixtures/demo-ids.csv"

echo "[spar-demo-autosync] Starting demo-only sync (interval=${INTERVAL}s, bank=${BANK_CODE}/${BRANCH_CODE})..."

sync_once() {
  tmp_rows="$(mktemp)"
  tmp_err="$(mktemp)"
  tmp_sql="$(mktemp)"

  if [ -z "$DSN" ]; then
    echo "[spar-demo-autosync] ERROR: REGISTRY_RO_DSN is empty; cannot query Refugee-Registry." >&2
    rm -f "$tmp_rows" "$tmp_err" "$tmp_sql"
    return 1
  fi

  if ! psql "$DSN" -At -F "$(printf '\t')" -c \
    "SELECT internal_record_id, COALESCE(functional_record_id, internal_record_id), COALESCE(first_name, ''), COALESCE(last_name, '')
     FROM g2p_register_refugees
     WHERE legal_status = 'RECOGNISED_REFUGEE' AND record_status = 'ACTIVE'
     ORDER BY internal_record_id;" > "$tmp_rows" 2>"$tmp_err"; then
    err_msg="$(head -n 3 "$tmp_err" | tr '\n' ' ')"
    echo "[spar-demo-autosync] ERROR: Failed to connect or authenticate to Refugee-Registry: ${err_msg}" >&2
    rm -f "$tmp_rows" "$tmp_err" "$tmp_sql"
    return 1
  fi

  reg_cnt="$(grep -cve '^[[:space:]]*$' "$tmp_rows" || true)"
  if [ "${reg_cnt:-0}" -gt 0 ]; then
    source_desc="Refugee-Registry (${reg_cnt} RECOGNISED_REFUGEE + ACTIVE)"
  elif [ -f "$FIXTURE_CSV" ]; then
    tail -n +2 "$FIXTURE_CSV" | tr ',' '\t' > "$tmp_rows"
    source_desc="fixtures/demo-ids.csv (Registry has 0 RECOGNISED_REFUGEE + ACTIVE rows)"
  else
    echo "[spar-demo-autosync] Registry has 0 eligible rows and no $FIXTURE_CSV found; nothing to sync."
    rm -f "$tmp_rows" "$tmp_err" "$tmp_sql"
    return 0
  fi

  {
    echo "BEGIN;"
    while IFS="$(printf '\t')" read -r internal_id functional_id first_name last_name; do
      [ -z "$internal_id" ] && continue
      account_number="$(printf '%s' "$functional_id" | tr -d '-')"
      fa_value="account_number:${account_number}.branch_code:${BRANCH_CODE}.bank_code:${BANK_CODE}.mobile_number:.email_address:.fa_type:BANK_ACCOUNT"
      full_name="$(printf '%s %s' "$first_name" "$last_name" | sed "s/'/''/g")"
      printf "INSERT INTO id_fa_mappings (id_value, fa_value, name, additional_info, active, created_at, updated_at) VALUES ('%s', '%s', '%s', '[{\"strategy_id\": 5}]'::json, true, NOW(), NOW()) ON CONFLICT (id_value) DO UPDATE SET fa_value = EXCLUDED.fa_value, name = EXCLUDED.name, active = true, updated_at = NOW();\n" \
        "$internal_id" "$fa_value" "$full_name"
    done < "$tmp_rows"
    echo "COMMIT;"
  } > "$tmp_sql"

  PGPASSWORD="${SPAR_DB_PASSWORD}" psql -v ON_ERROR_STOP=1 -h postgres -U "$SPAR_USER" -d "$SPAR_DB" -f "$tmp_sql" >/dev/null
  rm -f "$tmp_rows" "$tmp_err" "$tmp_sql"
  echo "[spar-demo-autosync] Synced from ${source_desc}."
}

while true; do
  sync_once || echo "[spar-demo-autosync] Sync attempt failed; retrying in ${INTERVAL}s." >&2
  sleep "$INTERVAL"
done
