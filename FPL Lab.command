#!/bin/zsh
# Dobbeltklik for at åbne FPL Lab. Kører appen allerede, åbnes siden bare.
cd "${0:A:h}" || exit 1
port=${FPL_PORT:-8501}
url="http://localhost:$port"
ready() { curl --silent --fail --max-time 2 --output /dev/null "$url/_stcore/health" }

if ready; then
  open "$url"
  exit
fi
echo "FPL Lab starter. Siden åbner om lidt."
echo "Appen kører, så længe dette vindue er åbent. Luk vinduet for at stoppe den."
(for i in {1..120}; do ready && open "$url" && break; sleep .5; done) &
exec .venv/bin/python -m streamlit run app.py --server.address 127.0.0.1 --server.port "$port" --server.headless true --browser.gatherUsageStats false
