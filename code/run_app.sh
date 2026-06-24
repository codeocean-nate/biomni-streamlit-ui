#!/usr/bin/env bash
# Launch the interactive Biomni chat UI (Streamlit) inside a Code Ocean
# Cloud Workstation. Open the forwarded port in the Code Ocean UI to use it.
#
# Local dev:  BIOMNI_DEMO_MODE=1 ./code/run_app.sh   (no API key / datalake needed)
set -euo pipefail
cd "$(dirname "$0")"

for _base in /opt/conda /opt/mambaforge /opt/miniconda3 "$HOME/miniconda3"; do
    if [ -f "$_base/etc/profile.d/conda.sh" ]; then
        # shellcheck disable=SC1091
        source "$_base/etc/profile.d/conda.sh"
        break
    fi
done
command -v conda >/dev/null 2>&1 && conda activate biomni_e1 2>/dev/null || true

PORT="${STREAMLIT_PORT:-8501}"
exec streamlit run streamlit_app.py \
    --server.port "${PORT}" \
    --server.address 0.0.0.0 \
    --server.headless true \
    --browser.gatherUsageStats false
