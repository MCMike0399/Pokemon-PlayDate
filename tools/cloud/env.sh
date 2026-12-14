#!/usr/bin/env bash
# Source this file. It exports the Playdate cloud environment.
# shellcheck shell=bash

if [[ -z "${HOME:-}" ]]; then
  printf 'cloud-env: HOME is unset\n' >&2
  return 1 2>/dev/null || exit 1
fi

export PLAYDATE_SDK_PATH="${HOME}/Developer/PlaydateSDK"
export POKERED_REFERENCE_DIR="${HOME}/Developer/Pokemon-PlayDate-env/pokered"
export KANTO_REFERENCE="${POKERED_REFERENCE_DIR}"
# This bootstrap owns Xvfb and openbox on :99. The image may already export
# another DISPLAY. Commands that source this file use :99.
export DISPLAY=:99
export PATH="${HOME}/Developer/Pokemon-PlayDate-env/venv/bin:${PLAYDATE_SDK_PATH}/bin:${PATH}"

_parcel="${HOME}/Developer/Pokemon-PlayDate-env/parcel-bundle"
if [[ -d "${_parcel}" ]]; then
  export PARCEL_BUNDLE_SOURCE="${_parcel}"
fi
unset _parcel
