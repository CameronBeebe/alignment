#!/bin/zsh
set -euo pipefail
cd "${0:A:h}"
export HF_HUB_OFFLINE=1
work=cache/alignment-word-confirmatory
mkdir -p "$work"
log="$work/run.log"
date -u '+%Y-%m-%dT%H:%M:%SZ Starting confirmatory study' >> "$log"
/usr/bin/caffeinate -i /opt/homebrew/anaconda3/bin/python3 -u alignment_word_confirm.py --run 2>&1 | /usr/bin/tee -a "$log"
