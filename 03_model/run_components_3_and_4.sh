#!/bin/bash
# Runs components 3 (uncertainty) and 4 (sensitivity) from start to finish, one step after the other, and writes
# everything the scripts print to a log file. Made to run in the background while you do other things.
#
# How to start it (in Terminal, from the repo folder, with the environment active):
#     conda activate mfe_env
#     nohup caffeinate -i bash 03_model/run_components_3_and_4.sh 1000 1000 > /dev/null 2>&1 &
#   - the two numbers: draws for step 3b (Monte Carlo) and step 4b (sensitivity); leave them out for a quick
#     test run (200 and 500)
#   - nohup: keeps it running when you close Terminal; caffeinate -i: keeps the Mac awake until it is done
#   - & : gives Terminal back to you straight away
#   - a third word starts the run at that step and skips the ones before it, e.g. ... 1000 1000 3b
#   - 0 draws for 3b keeps the Monte Carlo draws already saved (3b is the slow step; 3c and 3d still run)
# How to follow it:   tail -f ~/mfe_logs/latest.log      (stop following with ctrl-C; the run goes on)
# How to stop it:     pkill -f run_components_3_and_4
# The log is written outside OneDrive (~/mfe_logs), because OneDrive can swap a file that is being written, after which
# nothing more reaches it. It is copied to 04_results/logs/ when the run ends.
#
# The order: the quick steps first (4a–4d), so a mistake shows up within minutes, then the long Monte Carlo (3b),
# then 3c and 3d. If a step fails, the run stops there and the log says which step and why.
# Step 3a (finding broken distributions in ecoinvent / premise) is not rerun: the background has not changed.

set -e
DRAWS_3B=${1:-200}
DRAWS_4B=${2:-500}
FROM=${3:-4a}

cd "$(dirname "$0")/.."                       # the repo folder
REPO="$(pwd)"
mkdir -p ~/mfe_logs 04_results/logs
LOG="$HOME/mfe_logs/run_3_and_4_$(date +%Y-%m-%d_%H%M).log"
ln -sf "$LOG" ~/mfe_logs/latest.log
trap 'cp "$LOG" "$REPO/04_results/logs/" 2>/dev/null' EXIT

exec > "$LOG" 2>&1                            # from here on, everything goes to the log

notify() { osascript -e "display notification \"$1\" with title \"RAW model\"" 2>/dev/null || true; }
started=no
step() {                                      # step <folder> <script> [arguments]: run one script
    [ "${2:0:2}" = "$FROM" ] && started=yes
    if [ $started = no ]; then echo "(skipped $2)"; return; fi
    if [ "${2:0:2}" = "3b" ] && [ "$DRAWS_3B" = "0" ]; then echo "(skipped $2: 0 draws asked, the existing draws are used)"; return; fi
    echo "" ; echo "=== $(date +%H:%M:%S)  $2 ${*:3} ==="
    if ! (cd "03_model/$1" && python -u "$2" "${@:3}"); then
        echo ""; echo "=== $(date +%H:%M:%S)  FAILED in $2 (see the lines above); the run stops here ==="
        notify "Components 3 and 4: $2 failed"
        exit 1
    fi
}

echo "Components 3 and 4, started $(date '+%d %b %Y %H:%M'); draws: 3b $DRAWS_3B, 4b $DRAWS_4B; from step $FROM"
echo "git commit: $(git log --oneline -1)"
python -c "import bw2calc" || { echo "Brightway not found: run 'conda activate mfe_env' first"; exit 1; }

step 4_sensitivity_analysis 4a_check_sensitivity_ranges.py
step 4_sensitivity_analysis 4b_run_sensitivity.py "$DRAWS_4B"
step 4_sensitivity_analysis 4c_sensitivity_measures.py
step 4_sensitivity_analysis 4d_plot_sensitivity.py
step 3_uncertainty_analysis 3b_sample_unit_impacts.py "$DRAWS_3B"
step 3_uncertainty_analysis 3c_function_uncertainty.py
step 3_uncertainty_analysis 3d_plot_uncertainty.py

echo "" ; echo "=== $(date +%H:%M:%S)  ALL DONE ==="
notify "Components 3 and 4 are done"
