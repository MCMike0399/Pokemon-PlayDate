#!/usr/bin/env bash
# Cloud environment smoke. Sources env.sh, then runs the W0-0 checks.
set -euo pipefail

fail() {
  printf 'cloud-smoke: %s\n' "$*" >&2
  exit 1
}

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
# shellcheck source=tools/cloud/env.sh
. "${REPO}/tools/cloud/env.sh"
cd "${REPO}"

[[ -x "${PLAYDATE_SDK_PATH}/bin/pdc" ]] || fail "pdc not found at ${PLAYDATE_SDK_PATH}/bin/pdc"
[[ -x "${PLAYDATE_SDK_PATH}/bin/PlaydateSimulator" ]] || fail "PlaydateSimulator not found"
[[ -x "${PLAYDATE_SDK_PATH}/bin/pdutil" ]] || fail "pdutil not found"
[[ "$(tr -d '[:space:]' < "${PLAYDATE_SDK_PATH}/VERSION.txt")" == "3.1.2" ]] \
  || fail "SDK VERSION.txt is not 3.1.2"
command -v lua5.4 >/dev/null || fail "lua5.4 not on PATH"
xdpyinfo >/dev/null 2>&1 || fail "DISPLAY=${DISPLAY} has no X server"

compile_log="$(mktemp)"
set +e
make compile >"${compile_log}" 2>&1
compile_status=$?
set -e
if [[ "${compile_status}" -eq 0 ]]; then
  printf 'cloud-smoke: make compile ok\n'
else
  if ! grep -E -q 'transform dependency changed|SDK export changed|content pins changed|provenance' "${compile_log}"; then
    fail "make compile failed and the log is not the known provenance pin failure: $(tail -n 1 "${compile_log}")"
  fi
  printf 'cloud-smoke: make compile provenance pin failure accepted until W0-4c\n'
fi

parcel="${HOME}/Developer/Pokemon-PlayDate-env/parcel-bundle"
rm -rf "${parcel}"
python3 tools/harness/run.py --build-only --sdk "${PLAYDATE_SDK_PATH}" --output "${parcel}" snapshot \
  || fail "tools/harness/run.py --build-only failed"
export PARCEL_BUNDLE_SOURCE="${parcel}"
printf 'cloud-smoke: build-only ok %s\n' "${parcel}"

make test-harness || fail "make test-harness failed"
printf 'cloud-smoke: make test-harness ok\n'

make harness-smoke || fail "make harness-smoke failed"
printf 'cloud-smoke: make harness-smoke ok\n'

# Lua host modules that pass on b456876f once lua5.4 and the pinned pokered
# checkout exist. Twelve other Lua modules stay red for reasons later lanes own
# (Playdate import stub, /tmp/pokered, a missing gap_move_cases module). See
# docs/dev/CLOUD_ENV.md.
lua_modules=(
  tools.tests.test_battle_path
  tools.tests.test_capture_followup
  tools.tests.test_cinnabar_stay_motion
  tools.tests.test_dark_maps
  tools.tests.test_dig
  tools.tests.test_endgame_abilities
  tools.tests.test_fossil_revival
  tools.tests.test_fury_fake_mirror
  tools.tests.test_hidden_items
  tools.tests.test_lane_a_boulder_push_grid
  tools.tests.test_lane_a_seafoam_current
  tools.tests.test_lane_a_seafoam_current_warp
  tools.tests.test_lane_b_coast_scripts
  tools.tests.test_lane_b_searoutes
  tools.tests.test_lane_e_ability_message_order
  tools.tests.test_lane_e_battle_review
  tools.tests.test_lane_e_cerulean_thief_trigger
  tools.tests.test_lane_e_clip_patches
  tools.tests.test_lane_e_counter
  tools.tests.test_lane_e_departed_sprite_release
  tools.tests.test_lane_e_dialog_font
  tools.tests.test_lane_e_effect_message_order
  tools.tests.test_lane_e_hall_continue_boot
  tools.tests.test_lane_e_learn_pages
  tools.tests.test_lane_e_mart_list
  tools.tests.test_lane_e_message_queue
  tools.tests.test_lane_e_mewtwo_continue_actor
  tools.tests.test_lane_e_names
  tools.tests.test_lane_e_nil_player_reentry
  tools.tests.test_lane_e_pallet_fly_alias
  tools.tests.test_lane_e_party_status_type
  tools.tests.test_lane_e_possessive
  tools.tests.test_lane_e_postgame_residency
  tools.tests.test_lane_e_pursuit_switch
  tools.tests.test_lane_e_recoil_ko
  tools.tests.test_lane_e_swap_sfx
  tools.tests.test_lane_e_trainer_fifo
  tools.tests.test_lane_e_trainer_lease
  tools.tests.test_lane_e_type_display_names
  tools.tests.test_lane_e_yes_no_rows
  tools.tests.test_lane_h_fossils
  tools.tests.test_lane_k_champion_rival_starter
  tools.tests.test_lane_k_hof_continue_pallet
  tools.tests.test_lane_k_learn_name
  tools.tests.test_lane_k_message_queue
  tools.tests.test_lane_k_pokered_learnsets
  tools.tests.test_lane_k_shift_slots
  tools.tests.test_lane_k_trainer_movesets
  tools.tests.test_late_kanto_story
  tools.tests.test_link_cable
  tools.tests.test_lorelei_warp_arrival
  tools.tests.test_low_kick_payday_taunt_weather
  tools.tests.test_mewtwo_encounter
  tools.tests.test_play_time
  tools.tests.test_recharge_rampage_freeze
  tools.tests.test_remainder_maps
  tools.tests.test_title_idle
  tools.tests.test_transform
)
python3 -m unittest "${lua_modules[@]}" || fail "lua host subset failed"
printf 'cloud-smoke: lua host subset ok\n'
printf 'cloud-smoke: ok\n'
