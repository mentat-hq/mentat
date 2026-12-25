# runs still.py with a fake model, in WSL
here=$(cd "$(dirname "$0")" && pwd); py=/root/.local/share/uv/tools/mentat/bin/python
mkdir -p /tmp/w/proj /tmp/w/home; cd /tmp/w/proj; echo 'x = 1' > cart.py; git init -q . 2>/dev/null
$py $here/mk.py 60 8 > /tmp/w/s.json
$py $here/../scripts/uicheck/fake_ollama.py /tmp/w/s.json --port 12301 >/tmp/w/fake.log 2>&1 &
mkdir -p /tmp/w/home/.config/mentat; echo '{"trusted_folders":["/tmp/w/proj"]}' > /tmp/w/home/.config/mentat/access.json; sleep 1; HOME=/tmp/w/home MENTAT_LLAMACPP_API=http://127.0.0.1:12301 MENTAT_STILL_TERMINAL=1 $py -m mentat 2>/tmp/still.err; echo ended; sleep 60
